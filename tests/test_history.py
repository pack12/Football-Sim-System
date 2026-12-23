"""What the league remembers: books of games, stories, seasons on record, and what must stay a secret."""
import argparse
import json
from functools import partial

import pytest

from footballsim.app import game as app_game
from footballsim.app.game import Game
from footballsim.game.book import game_book
from footballsim.game.simulator import GameSimulator
from footballsim.league import commands, history
from footballsim.league.history import archive, career, game_story, kept, report, review, timeline
from footballsim.league.league import League, new_league
from footballsim.league.page import pack_league
from footballsim.league.season import GameResult
from footballsim.league.turns import open_spring, play_a_week, take_over
from test_app import quick

ME = "Harbormen"


def book(home, away, a, b, deficit=(0, 0), last="Q3 5:00"):
    return {"names": [home, away], "score": [a, b], "quarters": [[a, b], [0, 0], [0, 0], [0, 0]], "scoring": [[last, home, "a touchdown", a, b]],
            "deficit": list(deficit), "changes": 0, "stats": [], "turning": None, "stars": [[home, 1, "Somebody", "RB", {"carries": 20, "rush_yards": 100}]]}


def fast(teams, fixtures, seed, year, watch, page, progress=None, story=None):
    """Quick scores, with statistics and a book for your game, like the real thing."""
    out = []
    for r in quick(teams, fixtures, seed, year, watch, page, progress):
        men = {teams[t].roster["RB"].id: {"carries": 10, "rush_yards": 50.0 + r.week} for t in (r.home, r.away)}
        mine = watch in (r.home, r.away)
        out.append(GameResult(**vars(r) | {"stats": men, "book": book(r.home, r.away, r.home_score, r.away_score) if mine else None}))
    return out


@pytest.fixture
def league():
    made = new_league(3)
    made.pick(ME)
    return made


def finish(league, tmp_path):
    while not (league.season and league.season.over):
        play_a_week(league, tmp_path / "g.html", play=fast)
    league.season.unseen = None


def test_a_book_agrees_with_the_game():
    teams = list(new_league(3).teams.values())
    for seed in range(3):
        game = GameSimulator(teams[seed], teams[seed + 9], seed, keep_frames=False).play_game()
        b = game_book(game)
        assert b == json.loads(json.dumps(b)) and b["score"] == list(game.final.score)
        assert [sum(q[t] for q in b["quarters"]) for t in (0, 1)] == b["score"]
        assert b["scoring"][-1][3:] == b["score"] and len(b["stars"]) == 4
        assert 0 <= b["turning"]["before"] <= b["turning"]["after"] <= 100
        won = 0 if b["score"][0] > b["score"][1] else 1
        assert b["score"][0] == b["score"][1] or b["turning"]["team"] == b["names"][won]
        assert not any("[timeout" in s[2] or "declined" in s[2] for s in b["scoring"])


@pytest.mark.parametrize("mine, theirs, more, words", [
    (24, 21, {}, "hangs on"), (24, 17, {}, "beats"), (35, 10, {}, "runs away"), (20, 0, {}, "shuts out"), (27, 24, {"overtime": True}, "wins it in overtime"),
    (31, 24, {"deficit": (14, 7)}, "comes back from 14 down"), (24, 20, {"last": "Q4 1:12"}, "Boston wins it late"),
    (21, 24, {}, "falls just short"), (17, 24, {}, "loses to"), (3, 38, {}, "is routed"), (0, 10, {}, "is shut out"), (20, 23, {"overtime": True}, "falls in overtime"),
    (24, 31, {"deficit": (7, 14)}, "lets a 14-point lead slip"), (20, 24, {"last": "Q4 0:09"}, "wins it late"), (20, 20, {}, "tie")])
def test_headlines_say_what_happened(league, mine, theirs, more, words):
    league.start_season()
    f = next(f for f in league.season.fixtures(1) if ME in (f.home, f.away))
    home = f.home == ME
    a, b = (mine, theirs) if home else (theirs, mine)
    d = more.get("deficit", (0, 0))
    r = GameResult(1, f.home, f.away, a, b, more.get("overtime", False), 1)
    league.season.add([r], league.places)
    story = game_story(league, r, book(f.home, f.away, a, b, d if home else d[::-1], more.get("last", "Q3 5:00")))
    assert words in story["headline"] and story["won"] == (mine > theirs) and "That makes it" in story["lines"][0]


def test_a_season_is_on_record_before_it_is_replaced(league, tmp_path):
    finish(league, tmp_path)
    season, runner = league.season, league.teams[ME].roster["RB"]
    records = {t: r.text() for t, r in season.standings(league.places).records.items()}
    results, totals, champion = len(season.results), season.totals(), season.champion
    open_spring(league)
    h = league.history[0]
    assert h["year"] == 2026 and h["champion"] == champion and {t: r[0] for t, r in h["records"].items()} == records
    assert len(h["results"]) == results and h["players"][runner.id][5]["rush_yards"] == round(totals[runner.id]["rush_yards"], 1)
    assert h["review"]["record"] == records[ME] and h["review"]["ending"] and h["review"]["best"] and h["review"]["game"]
    assert len(h["games"]) == sum(ME in (r.home, r.away) for r in season.results) and all(g["book"] for g in h["games"]) and not league.books
    from footballsim.league.market import play_round
    while league.market:
        play_round(league)
    assert league.season.year == 2027 and league.history == [h]        # once, and still there
    assert career(league, runner.id)[0][0] == 2026 and "50" not in career(league, runner.id)[0][1]
    league.save(tmp_path / "l.json")
    assert League.load(tmp_path / "l.json") == league


def test_a_league_already_in_its_spring_is_rescued(league, tmp_path):
    finish(league, tmp_path)
    from footballsim.league.market import begin_offseason, play_round
    begin_offseason(league)         # as the version before this one did it
    assert not league.history
    while league.market:
        play_round(league)
    assert [h["year"] for h in league.history] == [2026] and league.history[0]["players"]


def test_a_season_without_a_team_of_yours_is_kept_too(league, tmp_path):
    finish(league, tmp_path)
    league.mine = None
    h = archive(league)
    assert h["champion"] and h["review"] is None and h["games"] == [] and archive(league) is None


def test_a_hidden_game_is_told_to_nobody(league, tmp_path):
    play_a_week(league, tmp_path / "g.html", play=fast)
    play_a_week(league, tmp_path / "g.html", play=fast)
    league.season.unseen = 2
    with pytest.raises(KeyError, match="not seen"):
        report(league, 2)
    assert report(league, 1)["story"]["headline"]
    page = json.dumps(pack_league(league))
    assert "books" not in page and "headline" not in page
    league.season.unseen = None
    assert report(league, 2)["week"] == 2


def test_a_book_belongs_to_the_team_you_ran(league, tmp_path):
    play_a_week(league, tmp_path / "g.html", play=fast)
    mine = next(r for r in league.season.results if ME in (r.home, r.away))
    assert kept(league, mine)
    other = next(t for t in league.teams if t not in (mine.home, mine.away))
    take_over(league, other)
    theirs = next(r for r in league.season.results if other in (r.home, r.away))
    assert kept(league, theirs) is None


def test_an_old_game_gets_its_book_by_being_played_again(tmp_path):
    """Really played, as before there were books."""
    league = new_league(3)
    league.pick(ME)
    season = league.start_season()
    f = next(f for f in season.fixtures(1) if ME in (f.home, f.away))
    from footballsim.league.matches import play_week
    r = play_week(league.teams, [f], league.seed, league.year, ME, tmp_path / "g.html")[0]
    whole, plain = r.book, GameResult(**vars(r) | {"book": None})
    season.add([plain], league.places)
    assert history.book_for(league, plain) == whole
    league.books.clear()
    history.write_missing_books(league)
    assert league.books == {1: whole}
    # A game this simulator would play differently has no book, and that is no reason to fail.
    league.books.clear()
    season.results[0] = GameResult(**vars(plain) | {"home_score": 99})
    assert report(league, 1)["book"] is None


def test_the_news_about_a_player(league):
    from footballsim.league.office import Office
    office = Office(league)
    man = league.teams[ME].players[-1]
    office.cut(ME, man)
    assert "release" in timeline(league, man.name)[0][2] and timeline(league, "Nobody Here") == []


# --- the browser and the commands -----------------------------------------

@pytest.fixture
def game(league, tmp_path, monkeypatch):
    monkeypatch.setattr(app_game, "play_a_week", partial(play_a_week, play=fast))
    league.save(tmp_path / "league.json")
    return Game(tmp_path / "league.json")


def test_the_browser_from_first_result_to_history(game):
    def play():
        game.play()
        game.wait()
        assert not game.report.get("error"), game.report
    play()
    with pytest.raises(KeyError, match="not seen"):
        game.result(1)
    assert game.state()["home"]["recent"] is None
    game.seen()
    assert game.result(1)["book"] and game.state()["home"]["recent"]["headline"]
    with pytest.raises(KeyError):
        game.review()
    while not game.league.season.over:
        play()
    if game.league.season.unseen:
        with pytest.raises(KeyError):
            game.review()
        game.seen()
    seen = game.review()
    assert game.history()["seasons"] == []
    game.spring()
    game.wait()
    assert game.history()["seasons"][0]["review"]["record"] == seen["record"] and game.review() == seen
    whole = game.history(2026)
    assert whole["games"][0]["headline"] and "players" not in whole and game.result(1, 2026)["story"]["headline"] == whole["games"][0]["headline"]
    with pytest.raises(KeyError, match="no record of 1999"):
        game.history(1999)
    man = game.league.teams[ME].players[0]
    assert "career" in game.player(man.id)


def test_the_commands(league, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(commands, "PAGE", tmp_path / "league.html")
    def do(command, **more):
        wanted = dict(command=command, file=tmp_path / "l.json", week=None, spoil=False, year=None) | more
        league_error = commands.run(argparse.Namespace(**wanted))
        return (league_error or "") + capsys.readouterr().out
    play_a_week(league, tmp_path / "g.html", play=fast)
    league.season.unseen = 1
    league.save(tmp_path / "l.json")
    assert "not seen that game" in do("report") and "No season is on record" in do("history")
    assert "That makes it" in do("report", spoil=True) and "That makes it" in do("report", week=1)
    league.season.unseen = None
    finish(league, tmp_path)
    archive(league)
    league.save(tmp_path / "l.json")
    assert "2026  Champions" in do("history") and "Games of the Harbormen" in do("history", year=2026)
