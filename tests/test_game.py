"""Build step 5: rules, kicks, coaches and whole games."""
from concurrent.futures import ProcessPoolExecutor
from statistics import mean

import pytest

from footballsim.engine.events import EventLog, Foul, Frame, PossessionChange
from footballsim.engine.geometry import FIELD_WIDTH, Vec2, turned_around
from footballsim.engine.playbook import COVERAGES
from footballsim.engine.resolvers.kicking import field_goal_chance
from footballsim.game.box_score import box_score, describe, tally
from footballsim.game.coach import CALLS, MatchupTable, PlayEvaluator, WinModel, expected_points
from footballsim.game.rules import RulesEngine
from footballsim.game.simulator import GameSimulator
from footballsim.game.state import GameState
from footballsim.game.teams import make_team

RULES = RulesEngine()


def play(seed, edge=0.0):
    game = GameSimulator(make_team("Home", seed, edge), make_team("Away", seed), seed, keep_frames=False).play_game()
    return game


def strong_home(seed):
    game = play(seed, 9.0)
    return game.final.score[0] - game.final.score[1]


@pytest.fixture(scope="module")
def games():
    with ProcessPoolExecutor(max_workers=6) as pool:
        return list(pool.map(play, range(1, 19)))


def log(end, x, *events, changes=(), fouls=(), time=5.0):
    """A finished play, as the rules see it."""
    out = EventLog({"QB": "offense", "LT": "offense", "CB1": "defense"})
    for kind, data in events:
        out.add(1.0, kind, **data)
    out.possession_changes = [PossessionChange(t, "CB1", at, how) for t, at, how in changes]
    out.fouls = [Foul(kind, who, (at, 20.0), t, True) for kind, who, at, t in fouls]
    out.frames, out.end_reason, out.end_time = [Frame(time, {}, (x, 20.0, 0.0))], end, time
    return out


AT_40 = GameState(down=3, distance=6.0, ball_on=40.0)


# --- downs and scoring ----------------------------------------------------

def test_a_gain_past_the_sticks_is_a_first_down():
    s = RULES.resolve(AT_40, log("tackled", 47))
    assert (s.down, s.distance, s.ball_on, s.offense) == (1, 10, 47, 0)


def test_short_of_the_sticks_moves_to_the_next_down():
    s = RULES.resolve(AT_40, log("tackled", 43))
    assert (s.down, s.distance, s.ball_on) == (4, 3, 43)


def test_failing_on_fourth_down_gives_the_ball_away_where_it_is():
    s = RULES.resolve(AT_40.but(down=4), log("incomplete", 60))
    assert (s.offense, s.down, s.ball_on) == (1, 1, 60)


def test_goal_to_go_never_asks_for_more_than_the_field_has():
    s = RULES.resolve(AT_40.but(ball_on=80.0, distance=10.0), log("tackled", 94))
    assert (s.down, s.distance) == (1, 6)


def test_touchdowns_safeties_and_field_goals_count():
    assert RULES.resolve(AT_40, log("touchdown", 100)).score == (6, 0)
    s = RULES.resolve(AT_40.but(ball_on=4.0), log("sack", -2, ("sack", {"rusher": "CB1", "x": -2.0})))
    assert s.score == (0, 2) and s.phase == "kickoff" and s.offense == 0    # who gave it up kicks
    kick = ("kick", {"player": "K", "type": "field_goal", "x": 62.5})
    assert RULES.resolve(AT_40.but(ball_on=70.0), log("field_goal", 110, kick)).score == (3, 0)
    missed = RULES.resolve(AT_40.but(ball_on=70.0), log("missed_field_goal", 110, kick))
    assert missed.score == (0, 0) and missed.offense == 1 and missed.ball_on == 37.5


# --- the ball changing hands ----------------------------------------------

def test_interception_return_sets_the_spot():
    s = RULES.resolve(AT_40, log("tackled", 35, changes=[(2.0, 55, "interception")]))
    assert (s.offense, s.down, s.ball_on) == (1, 1, 65)


def test_interception_returned_all_the_way_scores_for_the_defense():
    s = RULES.resolve(AT_40, log("touchdown", 0, changes=[(2.0, 55, "interception")]))
    assert s.score == (0, 6) and s.offense == 1 and s.phase == "try"


def test_interception_in_the_end_zone_is_a_touchback():
    s = RULES.resolve(AT_40, log("touchback", 104, changes=[(2.0, 104, "interception")]))
    assert (s.offense, s.ball_on) == (1, 20)


def test_momentum_into_his_own_end_zone_is_not_a_safety():
    s = RULES.resolve(AT_40, log("tackled", 101, changes=[(2.0, 97, "interception")]))
    assert s.score == (0, 0) and (s.offense, s.ball_on) == (1, 3)


def test_two_changes_give_the_first_offense_a_new_first_down():
    s = RULES.resolve(AT_40, log("tackled", 50, changes=[(2.0, 55, "interception"), (3.0, 50, "fumble")]))
    assert (s.offense, s.down, s.ball_on) == (0, 1, 50)


def test_punts():
    fourth, kick = AT_40.but(down=4), ("kick", {"player": "K", "type": "punt", "x": 26.0})
    assert RULES.resolve(fourth, log("touchback", 101, kick)).ball_on == 20
    downed = RULES.resolve(fourth, log("downed", 95, kick))
    assert (downed.offense, downed.ball_on) == (1, 5)


# --- penalties ------------------------------------------------------------

def test_holding_costs_ten_and_replays_the_down():
    play_ = log("touchdown", 100, fouls=[("holding", "LT", 41, 1.0)])
    foul, instead, team = RULES.options(AT_40, play_, RULES.resolve(AT_40, play_))
    assert team == 1 and (instead.down, instead.ball_on, instead.distance, instead.score) == (3, 30, 16, (0, 0))


def test_penalties_near_the_goal_are_half_the_distance():
    s = RULES.dead_ball_foul(AT_40.but(ball_on=4.0, distance=10.0), "false_start")
    assert s.ball_on == 2 and s.distance == 12
    s = RULES.dead_ball_foul(AT_40.but(ball_on=96.0, distance=4.0), "offside")
    assert s.ball_on == 98


def test_interference_wipes_out_an_interception():
    play_ = log("tackled", 30, changes=[(3.0, 60, "interception")], fouls=[("pass_interference", "CB1", 60, 2.0)])
    _, instead, team = RULES.options(AT_40, play_, RULES.resolve(AT_40, play_))
    assert team == 0 and (instead.offense, instead.down, instead.ball_on) == (0, 1, 60)


def test_fouls_on_both_teams_offset():
    play_ = log("tackled", 60, fouls=[("holding", "LT", 41, 1.0), ("illegal_contact", "CB1", 46, 1.0)])
    _, instead, team = RULES.options(AT_40, play_, RULES.resolve(AT_40, play_))
    assert team == -1 and (instead.down, instead.ball_on) == (3, 40)


# --- clock ----------------------------------------------------------------

def test_two_minute_warning_stops_the_clock_once():
    s = RULES.run_clock(GameState(quarter=2, clock=130.0, running=True), 30)
    assert s.clock == 120 and not s.running
    assert RULES.run_clock(s, 5).clock == 115


def test_second_half_is_kicked_by_the_other_team_with_new_timeouts():
    s = RULES.run_clock(GameState(quarter=2, clock=3.0, opening_kick=0, timeouts=(0, 1)), 6)
    assert (s.quarter, s.phase, s.offense, s.timeouts) == (3, "kickoff", 1, (3, 3))


def test_a_tie_goes_to_overtime_and_a_lead_does_not():
    end = GameState(quarter=4, clock=2.0)
    assert RULES.run_clock(end, 6).phase == "coin_toss"
    assert RULES.run_clock(end.but(score=(3, 0)), 6).phase == "over"


def test_overtime_gives_both_teams_the_ball():
    over, s = RULES.overtime_over, GameState(quarter=5)
    assert not over(s.but(score=(3, 0)), {0})       # a field goal, but the other team has its turn
    assert over(s.but(score=(3, 0)), {0, 1})
    assert over(s.but(score=(0, 6)), {0})           # the defense scored
    assert not over(s.but(score=(3, 3)), {0, 1})


# --- coaches --------------------------------------------------------------

def test_matchup_table_covers_every_call():
    cells = MatchupTable.load().cells
    assert set(cells) == set(CALLS) and all(set(row) == set(COVERAGES) for row in cells.values())


def test_win_chance_makes_sense():
    wins, s = WinModel().win_chance, GameState(quarter=4, clock=300.0, ball_on=50.0)
    assert wins(s, 0) + wins(s, 1) == pytest.approx(1)
    assert wins(s.but(score=(7, 0)), 0) > wins(s, 0) > wins(s.but(score=(0, 7)), 0)
    assert wins(s.but(score=(7, 0), clock=30.0), 0) > wins(s.but(score=(7, 0)), 0)
    assert expected_points(s.but(ball_on=80.0)) > expected_points(s.but(ball_on=20.0))


def coach():
    return GameSimulator(make_team("Home", 1), make_team("Away", 1), 1).coaches[0]


def test_coach_on_fourth_down():
    c, long = coach(), GameState(down=4, distance=12.0, ball_on=25.0, clock=600.0)
    assert all(c.call_offense(long).kind == "punt" for _ in range(20))
    assert all(c.call_offense(long.but(ball_on=78.0, distance=9.0)).kind == "field_goal" for _ in range(20))
    desperate = long.but(quarter=4, clock=40.0, score=(0, 6))
    assert all(c.call_offense(desperate).kind in ("pass", "run") for _ in range(20))


def test_coach_runs_out_the_clock():
    c = coach()
    s = GameState(quarter=4, clock=70.0, score=(3, 0), ball_on=50.0, timeouts=(3, 0))
    assert c.call_offense(s).kind == "kneel"
    assert c.call_offense(s.but(score=(0, 3))).kind != "kneel"
    assert c.use_timeout(s.but(score=(0, 3), clock=100.0, running=True), 1) is False    # the defense leads


def test_coach_throws_when_time_is_almost_out():
    c, s = coach(), GameState(quarter=4, clock=20.0, score=(0, 6), ball_on=50.0, down=2, distance=2.0, timeouts=(0, 3))
    assert all(c.call_offense(s).kind == "pass" for _ in range(40))


def test_coach_never_stops_the_clock_just_to_kneel():
    c, s = coach(), GameState(quarter=2, clock=7.0, ball_on=43.0, down=3, distance=2.0, running=True)
    assert not any(c.use_timeout(s, 0) for _ in range(20))
    assert c.call_offense(s.but(down=4)).kind != "kneel"


def test_coach_throws_more_when_it_is_third_and_long():
    c = coach()
    passes = lambda s: mean(c.call_offense(s).kind == "pass" for _ in range(80))
    assert passes(GameState(down=3, distance=12.0, ball_on=40.0)) > passes(GameState(down=3, distance=1.0, ball_on=40.0)) + 0.2


def test_field_goals_get_harder_with_distance():
    odds = [field_goal_chance(d) for d in (25, 35, 45, 55, 65)]
    assert odds == sorted(odds, reverse=True)
    assert odds[0] > 0.95 and 0.75 < odds[2] < 0.93 and odds[4] < 0.4


# --- whole games ----------------------------------------------------------

def test_turning_the_field_around_twice_changes_nothing():
    p = Vec2(30.0, 12.0)
    back = turned_around(turned_around(p))
    assert (back.x, back.y) == pytest.approx((p.x, p.y)) and turned_around(p) == Vec2(70.0, FIELD_WIDTH - 12.0)


def test_same_seed_plays_the_same_game():
    a, b = play(5), play(5)
    names = ("Home", "Away")
    assert [describe(p, names) for p in a.plays] == [describe(p, names) for p in b.plays]


def test_every_state_in_every_game_is_legal(games):
    for game in games:
        assert game.final.phase == "over"
        for p, q in zip(game.plays, game.plays[1:]):
            a, b = p.before, p.after
            for team in (0, 1):
                assert b.score[team] - a.score[team] in (0, 1, 2, 3, 6)
                assert 0 <= b.timeouts[team] <= 3
            assert b.quarter > a.quarter or b.clock <= a.clock + 1e-6
            assert q.before.score == b.score        # nothing happens between plays
            if b.phase == "play":
                assert 1 <= b.down <= 4 and 0 < b.ball_on < 100 and b.distance > 0
                assert b.ball_on + b.distance <= 100 + 1e-6
            if b.phase == "over" and b.quarter == 4:
                assert b.score[0] != b.score[1]


def test_the_score_adds_up(games):
    for game in games:
        for team in (0, 1):
            gained = sum(p.after.score[team] - p.before.score[team] for p in game.plays)
            assert gained == game.final.score[team]
        assert box_score(game).startswith("Home")


def test_games_look_like_football(games):
    """Wide on purpose. Step 6 compares these with real seasons."""
    stats = [s for g in games for s in tally(g)]
    average = lambda f: mean(f(s) for s in stats)
    assert 17 < mean(p for g in games for p in g.final.score) < 36
    assert 55 < average(lambda s: s.plays) < 78
    assert 9 < average(lambda s: s.drives) < 15
    assert 280 < average(lambda s: s.yards) < 480
    assert 1.5 < average(lambda s: s.penalties) < 8
    assert 2 < average(lambda s: s.punts) < 7
    assert 0.3 < average(lambda s: s.interceptions + s.fumbles_lost) < 2.5


def test_the_better_team_usually_wins():
    with ProcessPoolExecutor(max_workers=6) as pool:
        margins = list(pool.map(strong_home, range(30, 42)))
    assert sum(m > 0 for m in margins) >= 9 and mean(margins) > 5
