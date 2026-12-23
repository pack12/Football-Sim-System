"""Several leagues side by side, and kicks that are caught by the man standing under them."""
import argparse
import threading
from functools import partial

import pytest

from footballsim.app import game as app_game
from footballsim.app.game import Busy, Game
from footballsim.app.server import make_server
from footballsim.league import commands
from footballsim.league.league import League, new_league
from footballsim.league.saves import NOTE, Saves, current_save
from footballsim.league.season import GameResult
from footballsim.league.turns import play_a_week
from test_app import call, quick

ME = "Harbormen"


@pytest.fixture
def folder(tmp_path):
    league = new_league(3)
    league.pick(ME)
    league.save(tmp_path / "league.json")
    return tmp_path


@pytest.fixture
def game(folder):
    return Game(folder / "league.json")


def test_without_a_note_the_old_file_is_the_one(tmp_path):
    assert current_save(tmp_path) == tmp_path / "league.json"
    (tmp_path / NOTE).write_text("gone")
    assert current_save(tmp_path) == tmp_path / "league.json"
    (tmp_path / NOTE).write_text("../../etc/thing")
    assert current_save(tmp_path) == tmp_path / "league.json"


def test_a_new_league_leaves_the_others_alone(game, folder):
    before = (folder / "league.json").read_bytes()
    state = game.new_save("Second try", 77)
    assert state["home"]["phase"] == "no team" and state["league"]["mine"] is None and "Choose your team" in state["said"]
    assert current_save(folder).stem == "Second try" and League.load(folder / "Second try.json").seed == 77
    game.pick("Tides")
    assert (folder / "league.json").read_bytes() == before and League.load(folder / "Second try.json").mine == "Tides"
    assert game.load_save("league")["league"]["mine"] == ME and current_save(folder).stem == "league"
    assert Game(current_save(folder)).league.mine == ME        # and after a restart


def test_the_list_says_enough_to_know_a_save_again(game):
    game.new_save("Second try", 77)
    one, two = game.list_saves()["saves"]
    assert one["name"] == "Second try" and one["current"] and one["team"] == "" and one["seed"] == 77
    assert two["team"] == "Boston Harbormen" and not two["current"] and two["when"] == "before the first game" and two["saved"] > 0


def test_a_hidden_result_is_not_in_the_list(folder):
    league = League.load(folder / "league.json")
    season = league.start_season()
    season.add([GameResult(1, f.home, f.away, 30, 3, False, 1) for f in season.fixtures(1)], league.places)
    season.unseen = 1
    league.save(folder / "league.json")
    saves = Saves(folder)
    assert saves.about(folder / "league.json")["record"] == "0-0"
    season.unseen = None
    league.save(folder / "league.json")
    assert saves.about(folder / "league.json")["record"] in ("1-0", "0-1")


@pytest.mark.parametrize("name", ["", "   ", "../evil", "a/b", ".hidden", "x" * 41, "a.b", "nul\0", "League", "LEAGUE"])
def test_names_that_do_not_work(game, folder, name):
    files = sorted(p.name for p in folder.iterdir())
    with pytest.raises(KeyError):
        game.new_save(name)
    with pytest.raises(KeyError):
        game.copy_save("nothing")
    assert sorted(p.name for p in folder.iterdir()) == files and game.league.mine == ME


def test_copies_and_new_names(game, folder):
    game.copy_save("league")
    game.copy_save("league")
    assert {p.stem for p in folder.glob("*.json")} == {"league", "league copy", "league copy 2"}
    assert (folder / "league copy.json").read_bytes() == (folder / "league.json").read_bytes()
    game.rename_save("league", "Boston's run")
    assert game.file.stem == "Boston's run" == current_save(folder).stem
    game.pick("Tides")          # still saves to the right file
    assert League.load(folder / "Boston's run.json").mine == "Tides" and not (folder / "league.json").exists()
    game.rename_save("league copy", "League Copy")      # only the capitals
    assert "League Copy" in {s["name"] for s in game.list_saves()["saves"]}


def test_deleting_keeps_the_file_and_never_the_one_you_play(game, folder):
    with pytest.raises(KeyError, match="playing that one"):
        game.delete_save("league")
    for _ in range(2):
        game.copy_save("league")
        game.delete_save("league copy")
    assert {p.name for p in (folder / "deleted").iterdir()} == {"league copy.json", "league copy 2.json"}
    assert [s["name"] for s in game.list_saves()["saves"]] == ["league"]


def test_a_broken_file_is_shown_and_does_no_harm(game, folder):
    (folder / "Broken.json").write_text("{oops")
    assert "damaged" in next(s for s in game.list_saves()["saves"] if s["name"] == "Broken")["broken"]
    with pytest.raises(KeyError, match="damaged"):
        game.load_save("Broken")
    assert game.league.mine == ME and game.file.stem == "league" and current_save(folder).stem == "league"


def test_not_while_a_week_is_played(game, monkeypatch):
    gate = threading.Event()
    def slow(*args, **more):
        gate.wait(10)
        return quick(*args, **more)
    monkeypatch.setattr(app_game, "play_a_week", partial(play_a_week, play=slow))
    game.play()
    for action in (lambda: game.new_save("Another"), lambda: game.load_save("league")):
        with pytest.raises(Busy):
            action()
    gate.set()
    game.wait()
    assert game.league.season.week == 2


def test_over_the_wire(game):
    server = make_server(game, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    ours = {"X-Footballsim": "1"}
    try:
        assert call(server, "GET", "/api/saves")[0] == 200
        assert call(server, "POST", "/api/saves/new", {"name": "Wired", "seed": "5"})[0] == 403
        assert call(server, "POST", "/api/saves/new", {"name": "Wired", "seed": "five"}, **ours)[0] == 400
        assert call(server, "POST", "/api/saves/new", {"name": "Wired", "seed": "5"}, **ours)[0] == 200 and game.league.seed == 5
        assert call(server, "POST", "/api/saves/load", {"name": "../x"}, **ours)[0] == 400
        assert call(server, "POST", "/api/saves/load", {"name": "league"}, **ours)[0] == 200 and game.league.mine == ME
    finally:
        server.shutdown()
        server.server_close()


def test_the_command(folder, capsys):
    def do(**more):
        said = commands.run(argparse.Namespace(**dict(command="saves", file=current_save(folder), load=None, copy=None) | more))
        return (said or "") + capsys.readouterr().out
    assert "> league" in do() and "league copy" in do(copy="league")
    assert "> league copy" in do(load="league copy") and current_save(folder).stem == "league copy"
    assert "no save called" in do(load="nothing")


# --- kicks ----------------------------------------------------------------

def test_returners_do_not_let_kicks_drop():
    from footballsim.game.simulator import GameSimulator
    teams = list(new_league(24).teams.values())
    caught = bounced = 0
    for seed in range(8):
        for p in GameSimulator(teams[seed], teams[seed + 9], seed, keep_frames=False).play_game().plays:
            if p.kind == "kickoff" and p.log.first("kick_caught"):
                caught += 1
                bounced += bool(p.log.first("kick_landed"))
    assert caught > 40 and bounced <= 2


def test_a_kick_cannot_fall_through_a_man_between_two_steps():
    import random
    from types import SimpleNamespace as Any
    from footballsim.engine.geometry import Vec2
    from footballsim.engine.resolvers.kicking import KickModel
    from footballsim.engine.state import Side
    seen = []
    man = Any(id="R11", catch=object(), side=Side.DEFENSE, disabled_until=0, position=Vec2(93, 26), fair_catch=False,
              effective_ratings=Any(skill=lambda _: 100))
    # Just too high before him, and on the ground behind him: at neither step could he have caught it.
    ball = Any(position=Vec2(94.3, 26), height=-0.2, rolling=False, kick="kickoff", status=None)
    state = Any(ball=ball, agents={"R11": man}, time=4.0, log=Any(add=lambda t, kind, **d: seen.append(kind)), take_away=lambda *a: None)
    model = KickModel.__new__(KickModel)
    model.rng = random.Random(1)
    assert model._fielded(state, Vec2(92.8, 26), 1.95) and seen == ["kick_caught"]
