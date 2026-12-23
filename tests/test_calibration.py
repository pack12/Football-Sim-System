"""Build step 6: the yardstick itself. The comparison with real seasons is `python -m footballsim compare`."""
import pytest

from footballsim.calibration.metrics import METRICS, compare, measure
from footballsim.calibration.real import DATA, read_game, read_season
from footballsim.calibration.records import Drive, GameRecord, Snap
from footballsim.calibration.simulated import play_record, read_game as read_simulated
from footballsim.game.box_score import tally
from footballsim.game.simulator import GameSimulator
from footballsim.game.teams import make_team

BLANK = dict.fromkeys("""down two_point_attempt penalty penalty_type penalty_yards punt_blocked punt_in_endzone touchback
    kick_distance return_yards kickoff_returner_player_id sack qb_scramble complete_pass interception fumble_lost
    air_yards first_down_rush first_down_pass touchdown td_team field_goal_result""".split(), "")


def row(kind, drive=1, team="HOM", result="Punt", **more):
    return {**BLANK, "home_team": "HOM", "home_score": "7", "away_score": "3", "posteam": team, "play_type": kind,
            "fixed_drive": str(drive), "fixed_drive_result": result, "yardline_100": "70", "ydstogo": "10", "qtr": "1",
            "half_seconds_remaining": "1500", "score_differential": "0", "yards_gained": "0", "down": "1", **more}


def test_real_rows_become_records():
    game = read_game([
        row("kickoff", down="", kickoff_returner_player_id="x", return_yards="22"),
        row("pass", complete_pass="1", yards_gained="12", air_yards="5", first_down_pass="1"),
        row("no_play", penalty="1", penalty_type="False Start", penalty_yards="5", yardline_100="58"),
        row("run", qb_scramble="1", yards_gained="3", yardline_100="63"),
        row("pass", sack="1", yards_gained="-7", down="2"),
        row("punt", down="4", kick_distance="45", return_yards="5"),
        row("run", drive=2, team="AWY", result="Touchdown", yards_gained="9", yardline_100="9", touchdown="1", td_team="AWY"),
    ])
    assert game.score == (7, 3) and game.fouls == ["false_start"] and game.punt_nets == [40.0]
    assert [s.kind for s in game.snaps] == ["pass", "scramble", "sack", "punt", "run"]
    assert (game.snaps[0].yards, game.snaps[0].air, game.snaps[0].ball_on) == (12, 5, 30)
    assert [d.result for d in game.drives] == ["punt", "touchdown"]
    assert game.drives[0].after_kickoff and not game.drives[1].after_kickoff
    assert game.drives[1].red_zone and game.snaps[-1].touchdown
    assert game.kick_returns == [22.0]


def test_metrics_and_their_margin_of_error():
    snap = lambda yards: Snap(0, "run", 1, 10, 30, 1, 1500, 0, yards)
    same = [GameRecord((10, 20), [snap(4), snap(4)], [Drive(0, 30, "punt", False, True)]) for _ in range(4)]
    value, error = measure(same)["yards per carry"]
    assert (value, error) == (4, 0) and measure(same)["points per team"][0] == 15
    mixed = [GameRecord((0, 0), [snap(y)], []) for y in (0, 8, 0, 8)]
    assert measure(mixed)["yards per carry"] == (4, 2)
    assert measure([same[0]])["sacks per dropback"][0] != measure([same[0]])["sacks per dropback"][0]     # nothing to count
    names = [name for group in METRICS.values() for name in group]
    assert len(names) == len(set(names))


def test_simulated_records_agree_with_the_box_score():
    game = GameSimulator(make_team("Home", 3), make_team("Away", 3), 3, keep_frames=False).play_game()
    record, stats = read_simulated(game), tally(game)
    for team in (0, 1):
        mine = [s for s in record.snaps if s.team == team]
        assert sum(s.kind == "pass" for s in mine) == stats[team].attempts
        assert sum(s.complete for s in mine) == stats[team].completions
        assert sum(s.kind == "sack" for s in mine) == stats[team].sacks
        assert sum(s.yards for s in mine if s.kind in ("run", "scramble")) == pytest.approx(stats[team].rush_yards)
        assert sum(s.kind == "punt" for s in mine) == stats[team].punts
    assert record.score == game.final.score


def test_every_metric_can_be_measured_on_simulated_games():
    table = compare(measure([play_record(1)]), measure([play_record(2)]))
    assert all(name in table for group in METRICS.values() for name in group)


@pytest.mark.skipif(not (DATA / "play_by_play_2024.csv.gz").exists(), reason="the real data is not in the project")
def test_real_season_adds_up():
    season = read_season(2024)
    real = measure(season)
    assert len(season) == 272
    # Known figures for the 2024 regular season, to catch a misread column.
    assert real["points per team"][0] == pytest.approx(22.9, abs=0.3)
    assert real["completions"][0] == pytest.approx(65.3, abs=1.5)
    assert real["yards per carry"][0] == pytest.approx(4.4, abs=0.3)
