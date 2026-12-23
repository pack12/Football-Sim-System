"""How you like to watch: chosen before a new save, kept in it, and what every game of that save starts with."""
import json
import re
import threading
from pathlib import Path

import pytest

from footballsim import game_viewer
from footballsim.app.game import Busy, Game
from footballsim.app.server import make_server
from footballsim.league.league import League, new_league
from footballsim.league.viewing import CHOICES, check_viewing, kept_viewing, usual
from test_app import call

ME = "Harbormen"
USUAL = {"talk": "on", "only": "full", "speed": "1", "tags": "spot"}
MINE = {"talk": "off", "only": "key", "speed": "4", "tags": "number"}
OURS = {"X-Footballsim": "1"}


@pytest.fixture
def game(tmp_path):
    league = new_league(3)
    league.pick(ME)
    league.save(tmp_path / "league.json")
    return Game(tmp_path / "league.json")


def names(game):
    return sorted(p.name for p in game.file.parent.iterdir())


def test_the_choices_are_those_of_the_game_page():
    page = Path(game_viewer.__file__).with_suffix(".html").read_text(encoding="utf-8")
    for key, values in CHOICES.items():
        inside = re.search(rf'<select id="{key}".*?</select>', page, re.S).group()
        assert set(re.findall(r'value="([^"]+)"', inside)) == set(values)
    app = (Path(game_viewer.__file__).parent / "app" / "app.js").read_text(encoding="utf-8")
    offered = app[app.index("const VIEWS"):app.index("function viewingForm")]
    for key, values in CHOICES.items():     # and those of the page before a new save, in the same words
        part = offered[offered.index(f'["{key}"'):]
        inside = re.search(rf'<select id="{key}".*?</select>', page, re.S).group()
        for value, words in re.findall(r'value="([^"]+)"[^>]*>([^<]+)<', inside):
            assert f'["{value}", "{words}"' in part


def test_a_league_starts_as_usual_and_remembers(tmp_path):
    league = new_league(3)
    assert league.viewing == usual() == USUAL
    league.viewing = dict(MINE)
    league.save(tmp_path / "a.json")
    assert League.load(tmp_path / "a.json").viewing == MINE
    assert new_league(3).viewing == USUAL        # not shared between leagues


@pytest.mark.parametrize("version", [4, 3])
def test_older_files_load_as_usual(tmp_path, version):
    file = tmp_path / "old.json"
    new_league(3).save(file)
    data = json.loads(file.read_text())
    del data["viewing"]
    file.write_text(json.dumps(data | {"version": version}))
    assert League.load(file).viewing == USUAL


def test_strange_values_in_a_file_do_no_harm():
    assert kept_viewing({"talk": "off", "speed": 9, "tags": ["x"], "more": 1}) == USUAL | {"talk": "off"}
    assert kept_viewing([1]) == kept_viewing(None) == USUAL


@pytest.mark.parametrize("wrong", [{"colour": "red"}, {"speed": "3"}, {"speed": 1}, {"talk": True}, {"tags": ["spot"]}, {"only": None}, [], "fast", 5])
def test_what_the_game_page_does_not_offer_is_refused(game, wrong):
    with pytest.raises(KeyError):
        check_viewing(wrong)
    before, files = game.file.read_bytes(), names(game)
    with pytest.raises(KeyError):
        game.set_viewing(wrong)
    with pytest.raises(KeyError):
        game.new_save("Another", 5, wrong)
    assert game.file.read_bytes() == before and names(game) == files and game.league.mine == ME


def test_a_new_save_has_what_was_chosen(game):
    state = game.new_save("Quick", 5, MINE)
    assert state["viewing"] == MINE and state["home"]["phase"] == "no team"
    assert League.load(game.file).viewing == MINE and Game(game.file).state()["viewing"] == MINE
    assert game.pick("Tides")["viewing"] == MINE
    assert game.new_save("Plain", 5)["viewing"] == USUAL
    assert game.new_save("Partly", 5, {"speed": "2"})["viewing"] == USUAL | {"speed": "2"}


def test_a_failed_creation_changes_nothing(game):
    game.set_viewing(MINE)
    files = names(game)
    with pytest.raises(KeyError, match="already have"):
        game.new_save("league", 5, USUAL)
    assert names(game) == files and game.state()["viewing"] == MINE and game.league.mine == ME


def test_changing_them_later_changes_nothing_else(game):
    game.set_viewing({"speed": "1"})        # writes down the schedule, which comes with having a team
    before = json.loads(game.file.read_text())
    assert game.set_viewing({"talk": "off"})["viewing"] == USUAL | {"talk": "off"}
    assert game.set_viewing({"tags": "name"})["viewing"] == USUAL | {"talk": "off", "tags": "name"}
    after = json.loads(game.file.read_text())
    assert after.pop("viewing") != before.pop("viewing") and after == before
    game.job = {"text": "Playing"}
    with pytest.raises(Busy):
        game.set_viewing(MINE)


def test_every_save_has_its_own(game):
    game.new_save("Quick", 5, MINE)
    assert game.load_save("league")["viewing"] == USUAL and game.load_save("Quick")["viewing"] == MINE
    game.copy_save("Quick")
    game.set_viewing(USUAL)
    assert game.load_save("Quick copy")["viewing"] == MINE and game.load_save("Quick")["viewing"] == USUAL


def test_over_the_wire(game):
    server = make_server(game, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert json.loads(call(server, "GET", "/api/state")[1])["viewing"] == USUAL
        assert call(server, "POST", "/api/viewing", {"viewing": MINE})[0] == 403 and game.league.viewing == USUAL
        status, text = call(server, "POST", "/api/viewing", {"viewing": MINE}, **OURS)
        assert status == 200 and json.loads(text)["viewing"] == MINE and "Saved" in json.loads(text)["said"]
        for wrong in ({}, {"viewing": {"speed": "3"}}, {"viewing": {"x": "1"}}, {"viewing": 5}):
            status, text = call(server, "POST", "/api/viewing", wrong, **OURS)
            assert status == 400 and json.loads(text)["error"]
        new = {"name": "Wired", "seed": "5", "viewing": USUAL | {"tags": "name"}}
        assert call(server, "POST", "/api/saves/new", new)[0] == 403
        assert call(server, "POST", "/api/saves/new", new | {"viewing": {"tags": "hat"}}, **OURS)[0] == 400 and game.file.stem == "league"
        assert json.loads(call(server, "POST", "/api/saves/new", new, **OURS)[1])["viewing"]["tags"] == "name"
        assert json.loads(call(server, "POST", "/api/saves/new", {"name": "Older page"}, **OURS)[1])["viewing"] == USUAL
    finally:
        server.shutdown()
        server.server_close()
