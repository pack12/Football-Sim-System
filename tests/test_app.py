"""The game in the browser: the server, choosing a team, playing on, and what it must not give away."""
import http.client
import json
import random
import threading
from functools import partial

import pytest

from footballsim.app import game as app_game
from footballsim.app.game import Busy, Game
from footballsim.app.server import make_server
from footballsim.league.league import League, new_league
from footballsim.league.office import Office
from footballsim.league.season import GameResult
from footballsim.league.turns import play_a_week

ME = "Harbormen"


def quick(teams, fixtures, seed, year, watch, page, progress=None, story=None):
    """A week in no time."""
    rng, out = random.Random(fixtures[0].week), []
    for n, f in enumerate(fixtures, 1):
        a, b = rng.randrange(40), rng.randrange(40)
        out.append(GameResult(f.week, f.home, f.away, a, b + (a == b), False, 1, f.round, {}))
        if watch in (f.home, f.away):
            page.write_text(f"the game of week {f.week}")
        if progress:
            progress(n, len(fixtures))
    return out


@pytest.fixture
def game(tmp_path, monkeypatch):
    monkeypatch.setattr(app_game, "play_a_week", partial(play_a_week, play=quick))
    new_league(3).save(tmp_path / "league.json")
    return Game(tmp_path / "league.json")


def play(game):
    game.play()
    game.wait()
    assert not (game.report or {}).get("error"), game.report
    return game.state()


def test_a_first_visit_makes_a_league(tmp_path):
    game = Game(tmp_path / "saves" / "league.json")
    assert (tmp_path / "saves" / "league.json").exists()
    state = game.state()
    assert state["home"] == {"phase": "no team"} and len(state["league"]["teams"]) == 32
    with pytest.raises(KeyError, match="Choose a team"):
        game.play()


def test_choosing_and_changing_teams(game):
    assert game.pick(ME)["home"]["phase"] == "ready"
    assert League.load(game.file).mine == ME
    assert game.pick("Tides")["league"]["mine"] == "Tides"
    with pytest.raises(KeyError):
        game.pick("Nobody")
    assert game.league.mine == "Tides"


def test_a_week_and_its_secret(game):
    game.pick(ME)
    state = play(game)
    assert state["home"]["phase"] == "unseen" and state["home"]["last"]["week"] == 1 and state["job"] is None
    mine = next(r for r in game.league.season.results if ME in (r.home, r.away))
    # Outside the part that is there to be revealed, the score is nowhere.
    told = json.dumps([state["home"], state["report"], state["league"]["season"]["known"]["records"][ME]])
    assert f"{mine.home_score}, {mine.away_score}" not in told and "score" not in told
    assert game.watch(1).read_text() == "the game of week 1"
    assert game.seen()["home"]["phase"] == "ready" and League.load(game.file).season.unseen is None
    assert play(game)["home"]["last"]["week"] == 2
    with pytest.raises(KeyError, match="has not played in week 9"):
        game.watch(9)


def test_one_thing_at_a_time(game, monkeypatch):
    game.pick(ME)
    go = threading.Event()
    def slow(*args, **more):
        go.wait(10)
        return quick(*args, **more)
    monkeypatch.setattr(app_game, "play_a_week", partial(play_a_week, play=slow))
    before = game.file.read_text()
    game.play()
    assert game.state()["job"]["text"] == "Playing week 1"
    for action in (game.play, game.seen, lambda: game.pick("Tides")):
        with pytest.raises(Busy):
            action()
    assert game.file.read_text() == before
    go.set()
    game.wait()
    assert game.state()["home"]["phase"] == "unseen"


def test_typed_commands_and_the_browser_share_a_league(game):
    game.pick(ME)
    other = League.load(game.file)
    other.pick("Tides")
    other.save(game.file)
    assert game.state()["league"]["mine"] == "Tides"


def test_a_change_from_outside_is_never_overwritten(game, monkeypatch):
    game.pick(ME)
    def meddling(*args, **more):
        other = League.load(game.file)
        other.pick("Tides")
        other.save(game.file)
        return quick(*args, **more)
    monkeypatch.setattr(app_game, "play_a_week", partial(play_a_week, play=meddling))
    game.play()
    game.wait()
    assert "changed from somewhere else" in game.state()["report"]["error"]
    assert League.load(game.file).mine == "Tides" and not League.load(game.file).season.results


def test_a_failure_changes_nothing(game, monkeypatch):
    game.pick(ME)
    def broken(*args, **more):
        raise RuntimeError("oh no")
    monkeypatch.setattr(app_game, "play_a_week", partial(play_a_week, play=broken))
    before = game.file.read_text()
    game.play()
    game.wait()
    assert "oh no" in game.report["error"] and game.file.read_text() == before and game.job is None


def test_a_team_that_cannot_play_gets_help(game):
    game.pick(ME)
    league = League.load(game.file)
    Office(league).cut(ME, league.teams[ME].roster["K"])
    league.save(game.file)
    assert "needs 1 at K" in game.state()["home"]["wrong"]
    with pytest.raises(KeyError, match="needs 1 at K"):
        game.play()
    assert game.fill()["home"]["wrong"] is None


def test_an_offer_can_be_taken_once(game):
    game.pick(ME)
    for _ in range(9):
        state = play(game)
        if offers := [o for o in state["home"]["inbox"] if not o["problem"]]:
            break
    assert offers
    o = offers[0]
    offer = {k: o[k] for k in ("team", "gives", "wants")}
    after = game.accept(offer)
    mine = {p.id for p in game.league.teams[ME].players}
    assert set(o["gives"]) <= mine and not set(o["wants"]) & mine and "joined you" in after["said"]
    with pytest.raises(KeyError, match="no longer on the table"):
        game.accept(offer)


def test_a_whole_year(game):
    game.pick(ME)
    phases, state = set(), game.state()
    while state["home"]["phase"] != "over":
        phases.add(state["home"]["phase"])
        if state["home"]["phase"] == "unseen" and state["league"]["season"]["week"] > 18:
            assert state["home"]["next"] is None        # it would tell how the hidden game ended
        state = game.seen() if state["home"]["phase"] == "unseen" else play(game)
    assert phases == {"ready", "unseen"} and state["home"]["champion"] and state["home"]["ending"]
    with pytest.raises(KeyError, match="over"):
        game.play()
    for n in range(5):
        game.spring()
        game.wait()
        assert not game.report.get("error"), game.report
    state = game.state()
    assert state["report"]["over"] and state["home"]["phase"] == "ready" and state["league"]["year"] == 2027
    if state["home"]["wrong"]:
        game.fill()
    assert play(game)["league"]["season"]["week"] == 2


# --- the server -----------------------------------------------------------

@pytest.fixture
def server(game):
    server = make_server(game, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def call(server, method, path, body=None, **headers):
    port = server.server_address[1]
    link = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    link.request(method, path, json.dumps(body) if body is not None else None, headers)
    answer = link.getresponse()
    text = answer.read().decode()
    link.close()
    return answer.status, text


def test_the_pages_are_served(server):
    status, page = call(server, "GET", "/")
    assert status == 200 and "__DATA__" not in page and "/app.js" in page and "potential" not in page
    assert call(server, "GET", "/app.js")[0] == call(server, "GET", "/app.css")[0] == 200
    assert call(server, "GET", "/../league/league.py")[0] == 404 and call(server, "GET", "/game?week=x")[0] == 400
    assert server.server_address[0] == "127.0.0.1"          # nobody else on the network can reach it


def test_only_the_game_itself_can_change_things(server, game):
    pick = {"team": ME}
    assert call(server, "POST", "/api/pick", pick)[0] == 403
    assert call(server, "POST", "/api/pick", pick, **{"X-Footballsim": "1", "Host": "evil.example"})[0] == 403
    assert call(server, "GET", "/api/state", Host="evil.example")[0] == 403
    assert game.league.mine is None
    ours = {"X-Footballsim": "1"}
    status, text = call(server, "POST", "/api/pick", pick, **ours)
    assert status == 200 and json.loads(text)["league"]["mine"] == ME
    assert call(server, "POST", "/api/pick", {"team": "Nobody"}, **ours)[0] == 400
    assert call(server, "POST", "/api/accept", {"offer": 5}, **ours)[0] == 400
    assert call(server, "POST", "/api/pick", [1], **ours)[0] == 400 and call(server, "POST", "/api/nothing", {}, **ours)[0] == 404


def test_a_real_past_game_can_be_watched(tmp_path):
    """Played for real once, then made again by a program that did not play it."""
    new_league(3).save(tmp_path / "league.json")
    first = Game(tmp_path / "league.json")
    first.pick(ME)
    first.play()
    first.wait()
    assert first.report["yours"], first.report
    assert Game(tmp_path / "league.json").watch(1).read_bytes() == first.watch(1).read_bytes()


def test_a_new_save_shows_the_first_opponent_right_away(game):
    state = game.pick(ME)
    n = state["home"]["next"]
    f = next(f for f in game.league.season.fixtures(1) if ME in (f.home, f.away))
    assert n["name"] == "Week 1" and n["yours"] and {n["opponent"], ME} == {f.home, f.away}
    # Also for a save that was made before this, and it is the opponent he then really gets.
    old = League.load(game.file)
    old.season = None
    old.save(game.file)
    assert Game(game.file).state()["home"]["next"]["opponent"] == n["opponent"]
    assert {ME, n["opponent"]} == next({r.home, r.away} for r in play(game)["league"]["season"]["games"] and game.league.season.results if ME in (r.home, r.away))
