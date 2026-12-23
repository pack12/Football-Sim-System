"""Build step 2: five blockers against four rushers. Ranges are wide on purpose."""
from statistics import mean

import pytest

from footballsim.drills import FRONT_SPOTS, LINE_SPOTS, PassRushDrill
from footballsim.engine.actions import RushMove
from footballsim.engine.assignments import Protection
from footballsim.engine.geometry import Vec2
from footballsim.engine.memory import Habit
from footballsim.engine.players import (DefensiveLineTendencies, OffensiveLineTendencies,
                                        make_edge, make_ol, make_qb)

SPOT = Vec2(-7.5, 0)
LINE = {id: Vec2(*p) for id, p in LINE_SPOTS.items()}
FRONT = {id: Vec2(*p) for id, p in FRONT_SPOTS.items()}


def reps(n=300, players=None, shared_snaps=300, **look):
    drill = PassRushDrill(5, players, shared_snaps)
    return [drill.run(**look) for _ in range(n)]


def win_rate(results, rusher, by=2.5):
    return mean(r.won_at.get(rusher, 99) <= by for r in results)


@pytest.fixture(scope="module")
def straight():
    return reps(400)


def test_same_seed_replays_the_same_session():
    assert [r.log for r in reps(5, stunt="tackle_end")] == [r.log for r in reps(5, stunt="tackle_end")]


def test_protection_covers_everyone_and_leaves_one_helper():
    jobs = Protection(SPOT).assign(LINE, FRONT)
    assert sorted(j.target_id for j in jobs.values() if j.target_id) == sorted(FRONT)
    assert (jobs["LT"].target_id, jobs["RT"].target_id) == ("RE", "LE")


@pytest.mark.parametrize("star", FRONT_SPOTS)
def test_any_rusher_can_be_doubled(star):
    jobs = Protection(SPOT, help_on=star).assign(LINE, FRONT)
    order = list(LINE_SPOTS)
    helper = next(b for b, j in jobs.items() if j.target_id is None)
    owner = next(b for b, j in jobs.items() if j.target_id == star)
    assert jobs[helper].help_id == star
    assert abs(order.index(helper) - order.index(owner)) == 1


def test_too_many_rushers_is_refused():
    with pytest.raises(ValueError):
        Protection(SPOT).assign({"C": Vec2()}, FRONT)


def test_numbers_are_plausible(straight):
    assert 0.10 < win_rate(straight, "RE") < 0.25
    assert 0.03 < win_rate(straight, "DT") < 0.18
    held = mean(all(t > 2.5 for t in r.beaten_at.values()) for r in straight)
    assert 0.50 < held < 0.78
    assert 0.20 < mean((r.pressure_time or 9) <= 2.5 for r in straight) < 0.50
    assert mean(r.holding_calls > 0 for r in straight) < 0.09


def test_nobody_teleports(straight):
    for r in straight[:60]:
        for before, after in zip(r.log.frames, r.log.frames[1:]):
            for id, (x, y) in after.players.items():
                assert (Vec2(x, y) - Vec2(*before.players[id])).length < 1.5


def test_better_players_win_more(straight):
    star = {"RE": make_edge("RE", speed=88, agility=88, finesse=96, power=86)}
    wall = {"LT": make_ol("LT", pass_block=95, agility=74, strength=90)}
    assert win_rate(reps(players=star), "RE") > win_rate(straight, "RE") + 0.1
    assert win_rate(reps(players=wall), "RE") < win_rate(straight, "RE") - 0.04


def test_a_double_team_erases_a_star_but_frees_someone_else(straight):
    star = {"RE": make_edge("RE", speed=88, agility=88, finesse=96, power=86)}
    doubled = reps(players=star, help_on="RE")
    assert win_rate(doubled, "RE") < 0.08
    assert win_rate(doubled, "NT") > win_rate(straight, "NT")


def test_stunts_are_slower_and_beat_lines_without_chemistry(straight):
    strangers = reps(400, shared_snaps=0, stunt="end_tackle")
    veterans = reps(400, shared_snaps=3000, stunt="end_tackle")
    assert mean(r.exchange_clean for r in veterans) > mean(r.exchange_clean for r in strangers) + 0.2
    pressured = lambda rs, by: mean((r.pressure_time or 9) <= by for r in rs)
    assert pressured(strangers, 3.0) > pressured(veterans, 3.0)
    assert pressured(veterans, 2.5) < pressured(straight, 2.5)


def test_missed_exchange_is_blamed_on_both_blockers():
    results = [r for r in reps(shared_snaps=0, stunt="end_tackle") if r.exchange_clean is False]
    assert any(set(r.fault) == {"RG", "RT"} for r in results)


def test_a_drifting_quarterback_gives_up_the_edge(straight):
    drifting = reps(players={"QB": make_qb(awareness=45)})
    assert win_rate(drifting, "RE") > win_rate(straight, "RE") + 0.05
    blame = lambda rs: mean("QB" in r.fault for r in rs if r.fault)
    assert blame(drifting) > 0.5 > blame(straight)


def test_a_one_trick_rusher_gets_figured_out():
    bull = {"RE": make_edge("RE", finesse=60, power=80, tendencies=DefensiveLineTendencies(0))}
    drill = PassRushDrill(5, bull)
    before = drill.memory.expect(Habit.RUSH_MOVE, "RE")[RushMove.BULL]
    for _ in range(60):
        drill.run()
    assert drill.memory.expect(Habit.RUSH_MOVE, "RE")[RushMove.BULL] > before + 0.25


def test_holding_tendency_trades_wins_for_flags():
    def fouls(urge):
        line = {id: make_ol(id, tendencies=OffensiveLineTendencies(hold_when_beaten=urge))
                for id in LINE_SPOTS}
        return sum(len(r.log.fouls) for r in reps(players=line))

    assert fouls(100) > fouls(0) * 2
