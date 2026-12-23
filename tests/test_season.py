"""Build step 7, second part: the schedule, standings, tiebreakers, playoffs and the commands."""
import random
from collections import Counter, defaultdict
from pathlib import Path

import pytest

from footballsim.game.rules import RulesEngine
from footballsim.game.state import GameState
from footballsim.league import commands
from footballsim.league.league import League, new_league
from footballsim.league.names import TEAMS
from footballsim.league.page import pack_league
from footballsim.league.schedule import FIRST_BYE, LAST_BYE, WEEKS, make_schedule, pairings
from footballsim.league.season import ROUNDS, GameResult, Season, Standings, start_season
from footballsim.league.season_page import secret

PLACES = {t[3]: (t[0], t[1]) for t in TEAMS}


def divisions():
    out = defaultdict(list)
    for team, place in PLACES.items():
        out[place].append(team)
    return out


def result(home, away, a, b, week=1, round=""):
    return GameResult(week, home, away, a, b, False, 1, round)


def random_results(season, week, rng):
    """Made-up scores, so a whole season takes no time."""
    out = []
    for f in season.fixtures(week):
        a, b = rng.randrange(0, 45), rng.randrange(0, 45)
        out.append(GameResult(week, f.home, f.away, a, b + (a == b and bool(f.round)), False, week, f.round))
    return out


# --- schedule -------------------------------------------------------------

@pytest.mark.parametrize("year", range(2026, 2038))
def test_who_plays_whom(year):
    games = pairings(divisions(), year)
    home, met = Counter(h for h, _ in games), defaultdict(Counter)
    for h, a in games:
        met[h][a] += 1
        met[a][h] += 1
    assert len(games) == 272
    for team, place in PLACES.items():
        assert sum(met[team].values()) == 17 and home[team] in (8, 9)
        assert all(met[team][o] == 2 for o, p in PLACES.items() if p == place and o != team)
        assert max(n for o, n in met[team].items() if PLACES[o] != place) == 1
        assert sum(PLACES[o][0] != place[0] for o in met[team]) == 5


@pytest.mark.parametrize("seed", range(4))
def test_nobody_plays_twice_in_a_week_and_everyone_rests_once(seed):
    schedule = make_schedule(divisions(), 2026 + seed, random.Random(seed))
    weeks = defaultdict(list)
    for f in schedule:
        weeks[f.week] += [f.home, f.away]
    assert set(weeks) == set(range(1, WEEKS + 1))
    assert all(len(set(teams)) == len(teams) for teams in weeks.values())
    for team in PLACES:
        off = [w for w in weeks if team not in weeks[w]]
        assert len(off) == 1 and FIRST_BYE <= off[0] <= LAST_BYE
    assert sum(PLACES[f.home] == PLACES[f.away] for f in schedule if f.week == WEEKS) >= 12


# --- standings ------------------------------------------------------------

def test_records_count_wins_losses_ties_and_points():
    table = Standings(PLACES, [result("Gale", "Archers", 20, 10), result("Archers", "Gale", 7, 7, 2), result("Tides", "Gale", 30, 3, 3)])
    gale = table.records["Gale"]
    assert gale.text() == "1-1-1" and gale.percent == 0.5 and (gale.scored, gale.allowed) == (30, 47)
    assert gale.streak == "L1" and table.records["Tides"].streak == "W1"


def test_head_to_head_settles_a_division_tie():
    # Both 1-1. Archers have the far better point difference, but Gale beat them.
    table = Standings(PLACES, [result("Gale", "Archers", 10, 9), result("Tides", "Gale", 40, 0, 2), result("Archers", "Tides", 50, 0, 3)])
    order = table.division(("West", "Central"))
    assert order.index("Gale") < order.index("Archers")


def test_division_record_comes_before_point_difference():
    table = Standings(PLACES, [
        result("Gale", "Northmen", 10, 9), result("Solars", "Gale", 40, 0, 2),       # Gale: won inside the division
        result("Archers", "Solars", 50, 0, 2), result("Northmen", "Archers", 10, 9, 3)])     # Archers: lost inside it
    order = table.division(("West", "Central"))
    assert order.index("Gale") < order.index("Archers")


def test_conference_record_settles_a_wild_card_tie():
    table = Standings(PLACES, [
        result("Gale", "Condors", 10, 9), result("Tides", "Gale", 40, 0, 2),        # Gale: 1-0 in the West
        result("Wranglers", "Monarchs", 50, 0), result("Orcas", "Wranglers", 10, 9, 2)])     # Wranglers: 0-1 in the West
    order = table._order(["Wranglers", "Gale"], table._wild_card_steps)
    assert order == ["Gale", "Wranglers"]


def test_standings_always_name_everyone_once():
    for seed in range(5):
        season, rng = start_season(PLACES, 2026, seed, lambda t: 0), random.Random(seed)
        for week in range(1, 10):
            season.add(random_results(season, week, rng), PLACES)
        table = season.standings(PLACES)
        for conference in ("East", "West"):
            seeds = table.seeds(conference)
            assert sorted(seeds) == sorted(t for t, p in PLACES.items() if p[0] == conference)
            winners = {t[0] for p, t in table.divisions().items() if p[0] == conference}
            assert set(seeds[:4]) == winners
            assert [table.records[t].percent for t in seeds[4:]] == sorted((table.records[t].percent for t in seeds[4:]), reverse=True)


# --- playoffs -------------------------------------------------------------

@pytest.mark.parametrize("seed", range(6))
def test_playoffs_from_seeds_to_champion(seed):
    season, rng = start_season(PLACES, 2026, seed, lambda t: 0), random.Random(seed)
    while season.week <= WEEKS:
        season.add(random_results(season, season.week, rng), PLACES)
    table = season.standings(PLACES)
    seeds = {c: table.seeds(c)[:7] for c in ("East", "West")}
    first = season.fixtures(WEEKS + 1)
    assert {(f.home, f.away) for f in first} == {(s[i], s[7 - i]) for s in seeds.values() for i in (1, 2, 3)}
    sizes = []
    while not season.over:
        week = season.week
        games = season.fixtures(week)
        sizes.append(len(games))
        for f in games[:-1] if len(games) > 1 else ():
            s = seeds[PLACES[f.home][0]]
            assert PLACES[f.home][0] == PLACES[f.away][0] and s.index(f.home) < s.index(f.away)     # the better seed hosts
        if len(sizes) == 2:     # the first seed meets the worst one left
            for s in seeds.values():
                f = next(f for f in games if f.home == s[0])
                left = [f.away for f in games] + [f.home for f in games]
                assert f.away == max((t for t in s if t in left), key=s.index)
        season.add(random_results(season, week, rng), PLACES)
    assert sizes == [6, 4, 2, 1]
    last = season.results[-1]
    assert season.champion == last.winner and PLACES[last.home][0] != PLACES[last.away][0] and last.round == ROUNDS[-1]
    assert season.week == WEEKS + 5 and len(season.results) == 272 + 13


def test_playoff_games_cannot_end_tied():
    end = GameState(quarter=5, clock=1.0, score=(20, 20))
    assert RulesEngine().run_clock(end, 5).phase == "over"
    on = RulesEngine(must_win=True).run_clock(end, 5)
    assert on.phase == "play" and on.clock == 600


# --- statistics, saving and secrets ---------------------------------------

def test_totals_leave_out_the_playoffs():
    a = GameResult(1, "Gale", "Tides", 10, 3, False, 1, "", {7: {"sacks": 2}})
    b = GameResult(19, "Gale", "Tides", 10, 3, False, 1, ROUNDS[0], {7: {"sacks": 5}})
    season = Season(2026, [], [a, b])
    assert season.totals()[7] == {"sacks": 2, "games": 1} and season.totals(playoffs=True)[7]["sacks"] == 5
    assert not season.totals(without=a)


def test_a_season_survives_saving(tmp_path):
    league, rng = new_league(3), random.Random(3)
    league.pick("Boston")
    season = league.start_season()
    season.add([GameResult(**vars(r) | {"stats": {5: {"tackles": 3}}}) for r in random_results(season, 1, rng)], league.places)
    season.unseen = 1
    league.save(tmp_path / "l.json")
    assert League.load(tmp_path / "l.json") == league


def test_the_next_season_remembers_the_champion():
    league, rng = new_league(4), random.Random(4)
    season = league.start_season()
    while not season.over:
        season.add(random_results(season, season.week, rng), league.places)
    champion = season.champion
    assert league.start_season() is not season and league.champions == [(2026, champion)] and league.season.year == 2027


def test_a_secret_result_is_nowhere_in_what_the_page_shows():
    league, rng = new_league(3), random.Random(8)
    league.pick("Boston")
    season = league.start_season()
    season.add(random_results(season, 1, rng), league.places)
    season.unseen = 1
    data, mine = pack_league(league)["season"], secret(league)
    assert mine and "Harbormen" in (mine.home, mine.away)
    assert data["known"]["records"]["Harbormen"][0] == "0-0" and data["full"]["records"]["Harbormen"][0] != "0-0"
    assert [g for g in data["games"] if len(g) > 4 and g[7]] == [[1, mine.home, mine.away, "", mine.home_score, mine.away_score, False, True]]
    season.unseen = None
    assert pack_league(league)["season"]["full"] is None


class Args:
    def __init__(self, folder, **more):
        self.file, self.out = folder / "league.json", folder / "replay.html"
        self.spoil = self.again = self.rest = self.away = False
        self.weeks, self.week, self.against, self.seed = 1, None, None, None
        vars(self).update(more)


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """A league with a team, and games that take no time."""
    league = new_league(3)
    league.pick("Boston")
    league.save(tmp_path / "league.json")
    monkeypatch.setattr(commands, "PAGE", tmp_path / "league.html")
    monkeypatch.setattr(commands, "play_week", lambda teams, fixtures, seed, year, watch, page, story=None:
                        random_results(Season(year, fixtures), fixtures[0].week, random.Random(fixtures[0].week)))
    return tmp_path


def test_next_hides_your_result_and_tells_it_later(folder, capsys):
    commands.play_next(Args(folder))
    said = capsys.readouterr().out
    assert "Boston Harbormen" not in said.split("Next is")[0] and "ready to watch" in said and "Next is week 2" in said
    commands.show_season(Args(folder))
    assert "0-0" in next(l for l in capsys.readouterr().out.splitlines() if "yours" in l)
    commands.play_next(Args(folder))
    assert capsys.readouterr().out.startswith("Last time: ")


def test_a_whole_season_by_command(folder, capsys):
    commands.play_next(Args(folder, weeks=5))
    assert League.load(folder / "league.json").season.week == 6
    commands.play_next(Args(folder, rest=True, spoil=True))
    said = capsys.readouterr().out
    league = League.load(folder / "league.json")
    assert league.season.over and "champions" in said and all(r in said for r in ROUNDS)
    with pytest.raises(KeyError, match="season is over"):
        commands.play_next(Args(folder))
    commands.show_season(Args(folder, again=True))
    assert League.load(folder / "league.json").year == 2027


def test_a_real_week_and_watching_it_again(tmp_path, monkeypatch, capsys):
    """Every game for real, once, in this file."""
    monkeypatch.setattr(commands, "PAGE", tmp_path / "league.html")
    league = new_league(3)
    league.pick("Boston")
    league.save(tmp_path / "league.json")
    commands.play_next(Args(tmp_path, spoil=True))
    season = League.load(tmp_path / "league.json").season
    assert len(season.results) == 16 and all(r.stats for r in season.results)
    page = (tmp_path / "replay.html").read_text()
    commands.watch(Args(tmp_path, week=1, out=tmp_path / "again.html"))
    assert (tmp_path / "again.html").read_text() == page
    with pytest.raises(KeyError, match="has not played in week 2"):
        commands.watch(Args(tmp_path, week=2))


def test_backs_and_linemen_rotate():
    from footballsim.game.simulator import GameSimulator
    league = new_league(3)
    game = GameSimulator(league.teams["Gale"], league.teams["Tides"], 1, keep_frames=False).play_game()
    backs = Counter(p.names["RB"] for p in game.plays if p.kind in ("run", "pass") and p.log)
    assert set(backs) == {"RB", "RB2"} and 0.45 < backs["RB"] / sum(backs.values()) < 0.85
    ends = {p.names["RE"] for p in game.plays if p.kind in ("run", "pass") and p.log}
    assert ends == {"RE", "RE2"}


def test_a_back_stays_in_against_a_blitz():
    from footballsim.passplay import PassGame
    game = PassGame(1)
    stays = lambda coverage: sum(bool(game.run("curl_flat", coverage).log.first("stays_in")) for _ in range(40))
    assert stays("fire_zone") > 20 and stays("cover_3") == 0
