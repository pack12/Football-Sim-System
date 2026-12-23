"""Build step 7, first part: teams, rosters, saving, and the pages and commands around them."""
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from statistics import mean, pstdev

import pytest

from footballsim.game.box_score import player_stats, tally
from footballsim.game.simulator import GameSimulator
from footballsim.game.teams import COVER, DEFENSE, OFFENSE, WALL
from footballsim.game_viewer import far_apart, pack_game, team_colors
from footballsim.league.league import League, check, new_league
from footballsim.league.names import TEAMS
from footballsim.league.page import pack_league
from footballsim.league.talent import CARRIED, STARTERS, depth_chart, group_of, overall, problems

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def league():
    return new_league(11)


@pytest.fixture(scope="module")
def game(league):
    teams = list(league.teams.values())
    return GameSimulator(teams[0], teams[17], 4, keep_frames=False).play_game()


def test_the_league_is_put_together_right(league):
    assert len(league.teams) == 32 and not check(league)
    assert set(Counter(league.places.values()).values()) == {4} and len(set(league.places.values())) == 8
    assert len({t[3] for t in TEAMS}) == 32
    men = [p for t in league.teams.values() for p in t.players]
    assert len({p.name for p in men}) == len({p.id for p in men}) == len(men) == 32 * 53
    assert set(league.potential) == {p.id for p in men + league.free_agents}
    for t in league.teams.values():
        assert Counter(group_of(p) for p in t.players) == CARRIED
        assert len({p.number for p in t.players}) == 53
        assert t.coach.name


def test_the_best_man_starts(league):
    for t in league.teams.values():
        chart = t.roster
        starters = {chart[id].id for id in (*OFFENSE, *DEFENSE, "K", "P")}
        assert len(starters) == 24
        for group in STARTERS:
            men = [p for p in t.players if group_of(p) == group]
            worst = min(overall(p) for p in men if p.id in starters)
            assert all(overall(p) <= worst for p in men if p.id not in starters)
        for unit in (COVER, WALL):
            on = [chart[id].id for id in unit]
            assert len(set(on)) == len(on) and not starters & set(on)


def test_average_starters_are_what_the_engine_was_tuned_for():
    leagues = [new_league(s) for s in range(6)]
    for group in STARTERS:
        best = [overall(p) for q in leagues for t in q.teams.values()
                for p in sorted((p for p in t.players if group_of(p) == group), key=overall)[-STARTERS[group]:]]
        assert mean(best) == pytest.approx(75, abs=0.6)


def test_there_are_stars_and_there_are_good_and_bad_teams():
    leagues = [new_league(s) for s in range(12)]
    stars = mean(sum(overall(p) >= 89.5 for t in q.teams.values() for p in t.players) for q in leagues)
    assert 3 < stars < 25
    spread = mean(pstdev(sum(q.strength(t)) / 2 for t in q.teams.values()) for q in leagues)
    assert 1.6 < spread < 2.5       # about 5 points a game, as in the NFL


def test_the_same_seed_makes_the_same_league(league):
    assert new_league(11) == league and new_league(12) != league


def test_saving_loses_nothing(league, tmp_path):
    league.pick("seattle")
    league.save(tmp_path / "deep" / "league.json")
    assert League.load(tmp_path / "deep" / "league.json") == league
    assert [p.name for p in (tmp_path / "deep").iterdir()] == ["league.json"]


def test_finding_a_team(league):
    assert league.find("Chicago") is league.find("gale") is league.find("Chicago Gale") is league.find("chic")
    with pytest.raises(KeyError, match="New York Empires or New Orleans Krewe"):
        league.find("new ")
    with pytest.raises(KeyError):
        league.find("")


def test_an_illegal_roster_is_noticed(league):
    men = league.teams["Gale"].players
    assert problems([p for p in men if group_of(p) != "QB"]) == ["needs 1 at QB and has 0"]
    assert "the limit is 53" in problems(men + men[:1])[0]


def test_a_trade_changes_who_plays(league):
    men = list(league.teams["Gale"].players)
    star = max((p for t in league.teams.values() for p in t.players if group_of(p) == "QB"), key=overall)
    chart = depth_chart([p for p in men if group_of(p) != "QB"] + [star])
    assert chart["QB"] is star


def test_player_statistics_add_up_to_the_team(game):
    totals, stats = [Counter(), Counter()], player_stats(game)
    for (team, _), line in stats.items():
        totals[team].update(line)
    for team, whole in enumerate(tally(game)):
        assert totals[team]["attempts"] == whole.attempts and totals[team]["completions"] == whole.completions
        assert totals[team]["completions"] == totals[team]["catches"]
        assert totals[team]["pass_yards"] == totals[team]["catch_yards"] == pytest.approx(whole.pass_yards, abs=20)
        assert totals[team]["carries"] == whole.rushes and totals[team]["thrown_away"] == whole.interceptions
        # A passer who runs out of bounds behind the line is sacked by nobody.
        alone = sum(p.before.offense == team and bool(p.log) and p.log.end_reason == "sack" and not p.log.first("sack")
                    for p in game.plays)
        assert totals[1 - team]["sacks"] == whole.sacks - alone and totals[1 - team]["interceptions"] == whole.interceptions


def test_the_viewer_knows_everybody(game):
    data = pack_game(game)
    assert [len(s) for s in data["squads"]] == [53, 53]
    text = " ".join(p["text"] for p in data["plays"])
    assert game.teams[0].roster["QB"].short_name in text and "QB " not in text
    for play in data["plays"]:
        for team, man, _, amount in play["credits"]:
            assert 0 <= man < 53 and team in (0, 1) and amount
        if "men" in play:
            assert len({(t, m) for t, m in zip(play["teams"], play["men"])}) == 22     # nobody is on the field twice


def test_teams_can_always_be_told_apart(league):
    teams = list(league.teams.values())
    for home in teams:
        for away in teams:
            if home is not away:
                assert far_apart(*team_colors(home, away))


def test_the_page_does_not_give_away_potential(league):
    page = json.dumps(pack_league(league))
    assert "potential" not in page and len(pack_league(league)["teams"]) == 32


def command(folder, *words):
    done = subprocess.run([sys.executable, "-m", "footballsim", *words], cwd=folder, capture_output=True, text=True,
                          env={"PYTHONPATH": str(ROOT), "PATH": "/usr/bin:/bin"})
    return done.returncode, done.stdout + done.stderr


def test_the_commands_from_start_to_finish(tmp_path):
    assert command(tmp_path, "roster") == (1, "There is no league yet. Make one with: python3 -m footballsim league --new\n")
    assert command(tmp_path, "league", "--new", "--seed", "3")[0] == 0
    code, said = command(tmp_path, "watch")
    assert code == 1 and "have not picked a team" in said
    code, said = command(tmp_path, "league", "--pick", "Denver")
    assert code == 0 and "Denver Summits" in said and "<- yours" in said
    code, said = command(tmp_path, "roster")
    assert code == 0 and said.startswith("Denver Summits") and said.count("\n") == 53 + 4
    code, said = command(tmp_path, "watch", "--away", "--seed", "2")
    assert code == 0 and "Denver Summits at " in said and (tmp_path / "replay_game.html").exists()
    # Starting over keeps the old league.
    before = (tmp_path / "saves" / "league.json").read_text()
    assert command(tmp_path, "league", "--new", "--seed", "4")[0] == 0
    assert (tmp_path / "saves" / "league-old-1.json").read_text() == before
