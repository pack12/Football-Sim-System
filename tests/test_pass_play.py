"""Build step 3: full pass plays, 11 on 11. Ranges are wide on purpose."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import fields, is_dataclass
from functools import partial
from itertools import product
from statistics import mean

import pytest

from footballsim.engine.geometry import Vec2
from footballsim.engine.players import make_cb, make_edge, make_lb, make_qb, make_s
from footballsim.engine.playbook import CONCEPTS, COVERAGES, line_up_defense, line_up_offense
from footballsim.engine.state import PlayerAgent, PlayState
from footballsim.engine.view import ViewBuilder
from footballsim.passplay import PassGame, run_mix


def mix(n=480, **players):
    """Separate games, so they can run side by side."""
    with ProcessPoolExecutor(max_workers=6) as pool:
        games = pool.map(partial(run_mix, reps=n // 6, players=players), range(1, 7))
        return [p for game in games for p in game]


def thrown(plays):
    return [p for p in plays if p.throw_time is not None]


def rate(plays, outcome):
    return mean(p.outcome == outcome for p in plays)


@pytest.fixture(scope="module")
def normal():
    return mix(960)


@pytest.mark.parametrize("concept,coverage", list(product(CONCEPTS, COVERAGES)))
def test_every_call_puts_eleven_men_a_side_in_legal_spots(concept, coverage):
    offense = line_up_offense(CONCEPTS[concept], 30)
    for press in (False, True):
        defense = line_up_defense(COVERAGES[coverage], 30, press)
        assert len(offense) == len(defense) == 11
        assert all(spot.x < 30 for spot, _ in offense.values())
        assert all(spot.x > 30 for spot, _ in defense.values())
        spots = [spot for spot, _ in (*offense.values(), *defense.values())]
        for i, a in enumerate(spots):
            assert all((a - b).length > 0.6 for b in spots[i + 1:])
    assert set(CONCEPTS[concept].reads) <= set(CONCEPTS[concept].routes)


def test_same_seed_replays_the_same_game():
    a, b = PassGame(4), PassGame(4)
    for concept in ("mesh", "flood"):
        assert a.run(concept, "fire_zone").log == b.run(concept, "fire_zone").log


def test_every_play_ends_cleanly():
    game = PassGame(3)
    for concept, coverage in product(CONCEPTS, COVERAGES):
        log = game.run(concept, coverage, press=True).log
        assert log.end_reason in {"tackled", "ran_out", "touchdown", "incomplete", "interception",
                                  "sack", "throw_away", "fumble_lost", "fumble_recovered"}
        for before, after in zip(log.frames, log.frames[1:]):
            for id, (x, y) in after.players.items():
                assert (Vec2(x, y) - Vec2(*before.players[id])).length < 2.0


def test_a_skill_outside_his_position_is_poor_but_a_typo_fails():
    rusher = make_edge().ratings
    assert rusher.skill("traffic") < 50
    with pytest.raises(KeyError):
        rusher.skill("trafic")


def test_no_view_leaks_the_truth_in_a_full_play(monkeypatch):
    def check(value):
        assert not isinstance(value, (PlayerAgent, PlayState))
        if is_dataclass(value):
            for f in fields(value):
                check(getattr(value, f.name))
        elif isinstance(value, dict):
            for v in value.values():
                check(v)
        elif isinstance(value, (list, tuple)):
            for v in value:
                check(v)

    build = ViewBuilder.build

    def checked(self, agent, state):
        view = build(self, agent, state)
        check(view)
        assert view.ball is not state.ball      # the ball is mutable, so views get a copy
        return view

    monkeypatch.setattr(ViewBuilder, "build", checked)
    PassGame(2).run("slant_flat", "cover_3")


def test_numbers_look_like_football(normal):
    passes = thrown(normal)
    caught = [p for p in normal if p.outcome == "catch"]
    assert 0.55 < rate(passes, "catch") < 0.74
    assert 0.005 < rate(passes, "interception") < 0.045
    assert 0.02 < rate(normal, "sack") < 0.11
    assert 6.0 < mean(p.yards for p in passes) < 10.5
    assert 3.5 < mean(p.after_catch for p in caught) < 8.0
    assert mean(p.detail == "touchdown" for p in normal) < 0.03     # from his own 30


def test_he_gets_past_his_first_read(normal):
    reads = [p.read for p in thrown(normal)]
    assert 0.2 < mean(r == 0 for r in reads) < 0.7
    assert mean(r >= 2 for r in reads) > 0.1


def test_blitzes_hurry_the_throw(normal):
    blitz = {"cover_1_blitz", "fire_zone", "cover_0"}
    hurried = mean(p.throw_time for p in thrown(normal) if p.coverage in blitz)
    assert hurried < mean(p.throw_time for p in thrown(normal) if p.coverage not in blitz) - 0.15     # less than it was: backs pick some of them up


def test_man_coverage_is_tighter_than_zone(normal):
    gap = lambda name: mean(p.separation for p in normal if p.coverage == name and p.separation is not None)
    assert gap("cover_1") < gap("cover_3")


def test_quarterback_matters(normal):
    good = mix(QB=make_qb(accuracy=97, awareness=95, arm=95))
    bad = mix(QB=make_qb(accuracy=52, awareness=50, arm=65))
    assert mean(p.yards for p in good) > mean(p.yards for p in bad) + 0.8


def test_pass_rush_matters(normal):
    star = partial(make_edge, speed=90, agility=88, finesse=97, power=90)
    rushed = mix(RE=star("RE"), LE=star("LE"))
    # By the end of a long play most passers feel something, so count the early ones.
    early = lambda plays: mean(any(c.time <= 2.3 for c in p.log.pressure_credit) for p in plays)
    assert early(rushed) > early(normal) + 0.08


def test_tackling_matters():
    backs = lambda t: {**{id: make_cb(id, tackling=t) for id in ("CB1", "CB2", "NB")},
                       **{id: make_s(id, tackling=t) for id in ("FS", "SS")},
                       **{id: make_lb(id, tackling=t) for id in ("MLB", "WLB")}}
    missed = lambda plays: mean(p.missed_tackles for p in plays if p.outcome == "catch")
    assert missed(mix(**backs(40))) > missed(mix(**backs(95))) + 0.1
