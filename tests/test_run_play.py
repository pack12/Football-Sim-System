"""Build step 4: run plays, fumbles and play action. Ranges are wide on purpose."""
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from itertools import product
from statistics import mean, median

import pytest

from footballsim.engine.geometry import Vec2
from footballsim.engine.players import make_dt, make_edge, make_ol, make_rb, make_te
from footballsim.engine.playbook import (COVERAGES, FRONT_SPOTS, GAPS, LINE_SPOTS, RUNS,
                                         fit_gaps, line_up_defense, line_up_run)
from footballsim.passplay import PassGame, run_passes
from footballsim.runplay import RunGame, run_run_mix


def mix(n=600, run=None, coverage=None, **players):
    with ProcessPoolExecutor(max_workers=6) as pool:
        games = pool.map(partial(run_run_mix, reps=n // 6, players=players, run=run,
                                 coverage=coverage), range(1, 7))
        return [r for game in games for r in game]


def yards(runs):
    return mean(min(r.yards, 25) for r in runs)     # one long score should not decide a test


@pytest.fixture(scope="module")
def normal():
    return mix(1200)


@pytest.mark.parametrize("run,coverage,side", list(product(RUNS, COVERAGES, (1.0, -1.0))))
def test_every_run_blocks_the_whole_front(run, coverage, side):
    defense = {id: spot for id, (spot, _) in line_up_defense(COVERAGES[coverage], 30).items()}
    offense = line_up_run(RUNS[run], side, 30, defense)
    assert len(offense) == 11
    assert all(spot.x < 30 for spot, _ in offense.values())
    targets = {offense[b][1].target_id for b in (*LINE_SPOTS, "TE")}
    assert set(FRONT_SPOTS) <= targets
    pullers = [b for b in LINE_SPOTS if offense[b][1].pull_to or offense[b][1].kick_out]
    assert len(pullers) == RUNS[run].pullers


def test_same_seed_replays_the_same_game():
    a, b = RunGame(4), RunGame(4)
    for run in RUNS:
        assert a.run_ball(run, "cover_3").log == b.run_ball(run, "cover_3").log


def test_every_run_ends_cleanly():
    game = RunGame(3)
    for run, coverage in product(RUNS, COVERAGES):
        log = game.run_ball(run, coverage, -1.0).log
        assert log.first("handoff")
        assert log.end_reason in {"tackled", "ran_out", "touchdown", "fumble_lost", "fumble_recovered"}
        for before, after in zip(log.frames, log.frames[1:]):
            for id, (x, y) in after.players.items():
                assert (Vec2(x, y) - Vec2(*before.players[id])).length < 1.6


def test_numbers_look_like_football(normal):
    assert 3.4 < mean(r.yards for r in normal) < 5.8
    assert 2.0 < median(r.yards for r in normal) < 4.2
    assert 0.08 < mean(r.yards <= 0.5 for r in normal) < 0.24
    assert 0.04 < mean(r.yards >= 9.5 for r in normal) < 0.15
    assert mean(r.fumble for r in normal) < 0.025
    assert mean(r.yards >= 19.5 for r in normal) < 0.07


def test_no_defense_is_helpless_against_the_run(normal):
    """A blitz can cost yards, but a call that always breaks means somebody has no job."""
    fire = mix(480, coverage="fire_zone")
    assert mean(r.yards >= 9.5 for r in fire) < 0.15
    assert yards(fire) < yards(normal) + 1.2


def test_counter_is_worth_calling(normal):
    counter = mix(480, run="counter")
    assert yards(counter) > yards(normal) - 1.2
    assert mean(r.yards <= 0.5 for r in counter) < 0.25


@pytest.mark.parametrize("coverage", COVERAGES)
def test_every_gap_has_one_owner(coverage):
    spots = line_up_defense(COVERAGES[coverage], 30)
    fits = {id: job.fit for id, (_, job) in spots.items() if getattr(job, "fit", None)}
    assert sorted(f.gap for f in fits.values()) == sorted(GAPS)
    assert set(FRONT_SPOTS) <= set(fits)
    # Shared out in order, so nobody has to cross a teammate to get to his gap.
    across = sorted(fits, key=lambda id: -spots[id][0].y)
    assert [fits[id].gap for id in across] == list(GAPS)


def test_a_light_box_leaves_an_outside_gap_open():
    fits = fit_gaps((("RE", 4.7, True), ("NT", 0.5, True), ("DT", -2.0, True), ("LE", -4.7, True),
                     ("MLB", 1.0, False), ("WLB", -3.5, False)))
    assert len(fits) == 6
    assert set(GAPS) - set(fits.values()) <= {"C_left", "C_right", "D_right"}


def test_a_gap_moves_with_its_linemen_but_not_with_a_puller():
    class Man:
        def __init__(self, y, vy=0.0):
            self.position, self.velocity = Vec2(29, y), Vec2(0, vy)
    fit = next(j.fit for _, j in line_up_defense(COVERAGES["cover_3"], 30).values()
               if getattr(j, "fit", None) and j.fit.gap == "B_left")
    left, right = fit.home + 0.75, fit.home - 0.75
    stay = {"LT": Man(left), "LG": Man(right)}
    slid = {"LT": Man(left + 1), "LG": Man(right + 1)}
    pulled = {"LT": Man(left), "LG": Man(right, -6.0)}
    assert abs(fit.y_now(stay.get) - fit.home) < 0.01
    assert abs(fit.y_now(slid.get) - fit.home - 1) < 0.01
    assert abs(fit.y_now(pulled.get) - fit.home) < 0.5


def test_linebackers_read_a_pulling_lineman():
    """Counter hides the handoff, so without the pull as a sign they would drop into coverage."""
    game = RunGame(6)
    depth = []
    for _ in range(30):
        log = game.run_ball("counter", "cover_3").log
        depth.append(log.frames[11].players["MLB"][0] - 30)
    assert mean(depth) < 5.0


def test_blitzing_inside_stuffs_the_run_more_than_two_deep(normal):
    stuffed = lambda name: mean(r.yards <= 0.5 for r in normal if r.coverage == name)
    assert stuffed("cover_1_blitz") > stuffed("cover_2") + 0.05


def test_linemen_matter(normal):
    good = {id: make_ol(id, run_block=94, strength=92, agility=70) for id in LINE_SPOTS}
    bad = {id: make_ol(id, run_block=55, strength=66, agility=50) for id in LINE_SPOTS}
    assert yards(mix(**good)) > yards(mix(**bad)) + 1.0


def test_defensive_front_matters(normal):
    wall = {id: make_dt(id, power=96, strength=95, agility=74) for id in ("NT", "DT")}
    wall |= {id: make_edge(id, power=94, strength=90, agility=84) for id in ("LE", "RE")}
    assert yards(mix(**wall)) < yards(normal) - 0.4


def test_running_back_matters():
    star = make_rb(speed=96, agility=95, elusiveness=97, break_tackle=92, awareness=90)
    plodder = make_rb(speed=66, agility=62, elusiveness=48, break_tackle=50, awareness=55)
    assert yards(mix(RB=star)) > yards(mix(RB=plodder)) + 0.8


def test_careless_backs_fumble_more_and_either_side_can_recover(normal):
    careless = mix(1200, RB=make_rb(ball_security=0))
    assert sum(r.fumble for r in careless) > 2 * sum(r.fumble for r in normal) + 10
    lost = mean(r.lost for r in careless if r.fumble)
    assert 0.33 < lost < 0.67       # about a coin flip


def test_play_action_moves_linebackers_and_takes_longer():
    plays = run_passes(("pa_crossers", "cover_3"), 5, 60)
    assert all(p.log.first("fake_handoff") for p in plays if p.throw_time)
    fooled = [p for p in plays if any(e.kind == "bit_on_fake" and e.data["player"] in ("MLB", "WLB")
                                      for e in p.log.events)]
    assert 0.2 < len(fooled) / len(plays) < 0.95
    assert mean(p.throw_time for p in plays if p.throw_time) > 2.0


def test_nobody_is_fooled_on_a_plain_pass():
    log = PassGame(1).run("curl_flat", "cover_3").log
    assert not log.first("fake_handoff") and not log.first("bit_on_fake")


def test_blame_survives_a_receiver_blocking_on_a_scramble():
    """He has no spot to protect, which used to crash the play."""
    from types import SimpleNamespace as Fake
    from footballsim.engine.playbook import CONCEPTS, line_up_offense
    from footballsim.engine.resolvers.blocking import BlockModel
    route = line_up_offense(CONCEPTS["mesh"], 30)["X"][1]
    rush = line_up_defense(COVERAGES["cover_3"], 30)["RE"][1]
    credits = []
    state = Fake(time=3.0, agents={"X": Fake(id="X", assignment=route)},
                 block_with=lambda id: Fake(run=True, blocker_ids=["X"]),
                 log=Fake(events=[], pressure_credit=credits, add=lambda *a, **k: None))
    BlockModel.credit(None, state, Fake(id="RE", assignment=rush, beaten=()), Fake(id="QB", position=Vec2(28, 26)))
    assert credits[0].at_fault == ("X",)
