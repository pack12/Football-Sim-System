"""The Roster screen: everything about one player, and what you can do with your own."""
import json
import threading
from urllib.parse import urlencode

import pytest

from footballsim.app.game import Game
from footballsim.app.server import make_server
from footballsim.league.league import League, new_league
from footballsim.league.office import Office
from footballsim.league.season import GameResult
from footballsim.league.talent import GROUPS, group_of, overall
from footballsim.league.talks import ContractOffer
from test_app import call

ME = "Harbormen"
OURS = {"X-Footballsim": "1"}


@pytest.fixture
def game(tmp_path):
    league = new_league(3)
    league.pick(ME)
    league.save(tmp_path / "league.json")
    return Game(tmp_path / "league.json")


def ending(game):
    return max((p for p in game.league.teams[ME].players if game.league.contracts[p.id].last == 2026
                and Office(game.league).market.value(p) < 14), key=overall)


def test_every_skill_is_there_for_every_position(game):
    for group in GROUPS:
        p = next(p for p in game.league.teams["Gale"].players if group_of(p) == group)
        shown = game.player(p.id)
        assert len(shown["skills"]) == len(set(p.ratings.skills) | {"speed", "strength", "agility", "awareness", "stamina", "durability"})
        assert sum(s["counts"] for s in shown["skills"]) == len(GROUPS[group][1])
        assert len({s["name"] for s in shown["skills"]}) == len(shown["skills"])
        assert shown["mine"] is None and shown["contract"]["years"] and "potential" not in json.dumps(shown)


def test_a_cornerbacks_tackling_can_be_seen(game):
    p = game.league.teams[ME].roster["CB1"]
    tackling = next(s for s in game.player(p.id)["skills"] if s["name"] == "tackling")
    assert tackling["value"] == round(p.ratings.skill("tackling")) and not tackling["counts"] and 55 < tackling["usual"] < 75


def test_only_your_own_players_can_be_changed(game):
    other, free = game.league.teams["Gale"].players[0], game.league.free_agents[0]
    assert game.player(free.id)["team"] == "" and game.player(free.id)["contract"] is None
    for p in (other, free):
        for action in (game.cut, game.restructure, game.shop, lambda id: game.extend(id, ContractOffer(1, 5, 0))):
            with pytest.raises(KeyError, match="not on your team"):
                action(p.id)
    with pytest.raises(KeyError, match="no such player"):
        game.player(999_999)


def test_an_extension_is_shown_first_and_then_signed(game):
    p = ending(game)
    before = game.file.read_text()
    mine = game.player(p.id)["mine"]
    deal = ContractOffer(3, mine["asks"][2], 0.0)
    seen = game.preview(p.id, deal)
    assert seen["ok"] and "Signed through 2029" in seen["text"] and game.file.read_text() == before
    deal = ContractOffer(3, mine["asks"][2] * 1.3, 0.0)
    done = game.extend(p.id, deal)
    assert done["accepted"] and League.load(game.file).contracts[p.id].last == 2029
    assert "signed through 2029" in game.player(p.id)["mine"]["extend"]


def test_low_offers_use_up_the_tries_even_after_a_restart(game):
    p = max(game.league.teams[ME].players, key=lambda p: (game.league.contracts[p.id].last <= 2027) * overall(p))
    low = ContractOffer(2, max(1.0, 0.4 * game.player(p.id)["mine"]["asks"][1]), 0.0)
    assert not game.extend(p.id, low)["accepted"]
    again = Game(game.file)
    assert again.player(p.id)["mine"]["tries"] == 1
    assert not again.extend(p.id, low)["accepted"]
    assert "not taking your calls" in again.player(p.id)["mine"]["extend"]
    with pytest.raises(KeyError, match="not taking your calls"):
        again.extend(p.id, low)


def test_nonsense_offers_are_refused_and_cost_no_try(game):
    p = ending(game)
    for bad in (ContractOffer(9, 10, 0.2), ContractOffer(2, 0.2, 0), ContractOffer(2, 10, 1.5), ContractOffer(5, 90, 1.0)):
        assert not game.preview(p.id, bad)["ok"]
        with pytest.raises(KeyError):
            game.extend(p.id, bad)
    assert game.player(p.id)["mine"]["tries"] == 3


def test_cutting_and_restructuring_do_what_they_said(game):
    office = Office(game.league)
    p = max(game.league.teams[ME].players, key=lambda p: game.league.contracts[p.id].can_restructure(2026))
    room = office.space(ME)
    assert game.player(p.id)["mine"]["restructure"]["amount"] > 1
    game.restructure(p.id)
    assert Office(game.league).space(ME) > room + 0.5
    q = game.league.teams[ME].players[-1]
    saved, room = game.player(q.id)["mine"]["saved"], Office(game.league).space(ME)
    assert "is released" in game.cut(q.id)["said"]
    assert Office(game.league).space(ME) == pytest.approx(room + saved, abs=0.1)
    assert all(m.id != q.id for m in League.load(game.file).teams[ME].players)


def test_what_shopping_finds_can_be_traded_for(game):
    men = sorted((p for p in game.league.teams[ME].players if group_of(p) not in ("K", "P")), key=overall, reverse=True)
    before = game.file.read_text()
    p, offers = next((p, o) for p in men if (o := game.shop(p.id)["offers"]))
    assert game.file.read_text() == before
    assert "joined you" in game.trade([p.id], [offers[0]["id"]])["said"]
    owner = Office(game.league).owner
    assert owner(p).name == offers[0]["team"] and any(m.id == offers[0]["id"] for m in game.league.teams[ME].players)


def test_the_other_gm_still_has_to_agree(game):
    worst = min(game.league.teams[ME].players, key=overall)
    star = max(game.league.teams["Tides"].players, key=overall)
    before = game.file.read_text()
    with pytest.raises(KeyError, match="say no"):
        game.trade([worst.id], [star.id])
    for sends, gets in (([], [star.id]), ([worst.id], []), ([worst.id], [game.league.free_agents[0].id]), ([worst.id], [worst.id])):
        with pytest.raises(KeyError):
            game.trade(sends, gets)
    assert game.file.read_text() == before


def test_the_weapon_race_on_his_page_keeps_a_hidden_game_secret(game):
    league = League.load(game.file)
    rb = next(p for p in league.teams[ME].players if group_of(p) == "RB" and not p.weapon)
    season = league.start_season()
    for week in (1, 2):
        season.add([GameResult(week, f.home, f.away, 3, 7, False, 1, "", {rb.id: {"powered": 5}} if ME in (f.home, f.away) else {})
                    for f in season.fixtures(week)], league.places)
    season.unseen = 2
    league.save(game.file)
    chase = lambda: next(c for c in game.player(rb.id)["chase"] if c["weapon"] == "Freight Train")["value"]
    assert chase() == "5"
    game.seen()
    assert chase() == "10"


def test_the_server_checks_what_it_is_sent(game):
    server = make_server(game, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        p = ending(game)
        assert call(server, "GET", f"/api/player?player={p.id}")[0] == 200
        terms = urlencode({"player": p.id, "years": 2, "pay": 9.5, "guaranteed": 20})
        assert call(server, "GET", f"/api/preview?{terms}")[0] == 200
        for path in ("/api/player", "/api/player?player=x", "/api/player?player=nan", f"/api/preview?player={p.id}"):
            assert call(server, "GET", path)[0] == 400
        for path, body in (("/api/cut", {}), ("/api/cut", {"player": "x"}), ("/api/cut", {"player": True}), ("/api/trade", {"sends": "a", "gets": [1]}),
                           ("/api/extend", {"player": p.id, "years": 2, "pay": "NaN", "guaranteed": 0})):
            assert call(server, "POST", path, body, **OURS)[0] == 400
        assert call(server, "POST", "/api/cut", {"player": p.id})[0] == 403         # without the header
        assert any(m.id == p.id for m in game.league.teams[ME].players)
        status, text = call(server, "POST", "/api/cut", {"player": p.id}, **OURS)
        assert status == 200 and "is released" in json.loads(text)["said"]
    finally:
        server.shutdown()
        server.server_close()
