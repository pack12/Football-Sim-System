"""Weapons (diagram 7): each one bends its number, and the answers in the design work."""
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from statistics import mean

import pytest

from footballsim.engine.playbook import CONCEPTS, COVERAGES, FRONT_SPOTS, RUNS
from footballsim.engine.players import make_dt, make_edge, make_ol, make_qb
from footballsim.engine.weapons import CATALOG, CONDITIONS, Hook, bend, has, own
from footballsim.game.coach import DefenseCall
from footballsim.game.simulator import GameSimulator
from footballsim.game.state import GameState
from footballsim.game.teams import make_team
from footballsim.league.arming import arm
from footballsim.league.league import League, new_league
from footballsim.league.talent import group_of
from footballsim.passplay import MAKERS, PassGame
from footballsim.runplay import RunGame

HOLDS = {"QB": "QB", "RB": "RB", "WR": "X", "OL": "LT", "EDGE": "RE", "DT": "NT", "LB": "MLB", "CB": "CB1", "S": "FS"}


def men(**weapons):
    return {spot: replace(MAKERS[spot](spot), weapon=name.replace("_", " ")) for spot, name in weapons.items()}


def passes(job):
    seed, weapons, calls, coverages, extra = job
    game = PassGame(seed, men(**weapons))
    return [game.run(calls[i % len(calls)], coverages[i % len(coverages)], **extra) for i in range(70)]


def runs(job):
    seed, weapons, calls, coverages, _ = job
    game = RunGame(seed, men(**weapons))
    return [game.run_ball(calls[i % len(calls)], coverages[i % len(coverages)], 1.0 if i % 2 else -1.0) for i in range(70)]


def both(play, weapons, calls, coverages, **extra):
    """The same players with and without."""
    jobs = [(s, w, calls, coverages, extra) for w in ({}, weapons) for s in range(6)]
    with ProcessPoolExecutor(max_workers=6) as pool:
        out = list(pool.map(play, jobs))
    return [p for r in out[:6] for p in r], [p for r in out[6:] for p in r]


# --- the catalog and the rules --------------------------------------------

def test_the_catalog_is_the_one_in_the_design():
    weapons = CATALOG.weapons.values()
    assert len(weapons) == 22
    assert sum(set(w.positions) <= {"QB", "RB", "WR", "OL"} for w in weapons) == 11
    for w in weapons:
        assert w.what and w.beat and w.effects and w.rarity in ("legendary", "epic", "rare")
        assert all(e.condition is None or e.condition in CONDITIONS for e in w.effects.values())
        calls = {**w.answers.get("offense", {}), **w.answers.get("defense", {})}
        assert set(calls) <= {*CONCEPTS, *RUNS, *COVERAGES}


class Fake:
    def __init__(self, id, player):
        self.id, self.player = id, player


class FakeState:
    def __init__(self):
        self.weapon_uses, self.time = {}, 1.0
        self.log = type("Log", (), {"weapon_events": {}, "add": lambda *a, **k: None})()


def test_two_weapons_cancel_only_on_the_same_number():
    wall = Fake("LT", replace(make_ol(), weapon="Brick Wall"))
    wrecker = Fake("RE", replace(make_edge(), weapon="Game Wrecker"))
    bat = Fake("RE", replace(make_edge(), weapon="No Fly Zone"))
    s = FakeState()
    assert bend(s, wall, Hook.BLOCK, 97.0) == bend(s, wall, Hook.BLOCK, 97.0, bat) == 88
    assert bend(s, wall, Hook.BLOCK, 97.0, wrecker) == 97 and bend(s, wrecker, Hook.BLOCK, 0.0, wall) == 0
    assert bend(s, wrecker, Hook.BLOCK, 0.0, bat) > 0


def test_a_weapon_can_run_out():
    s, back = FakeState(), Fake("LG", replace(make_ol(), weapon="Domino"))
    assert bend(s, back, Hook.DRIVE, 0.0) == 1 and bend(s, back, Hook.DRIVE, 0.0) == 0


def test_without_a_weapon_nothing_changes():
    plain = make_qb()
    assert not has(plain, Hook.DOUBT) and own(plain, Hook.DOUBT, 0.5) == 0.5
    log = PassGame(1).run("mesh", "cover_3").log
    assert not log.weapon_events and not log.first("weapon")


@pytest.mark.parametrize("name", CATALOG.weapons)
def test_every_weapon_plays_without_trouble(name):
    for group in CATALOG.get(name).positions:
        armed = men(**{HOLDS[group]: name})
        a, b = PassGame(2, armed), RunGame(2, armed)
        for i, coverage in enumerate(COVERAGES):
            assert a.run(list(CONCEPTS)[i], coverage).log.end_reason
            assert b.run_ball(list(RUNS)[i % 4], coverage).log.end_reason


# --- what they do, and how to beat them -----------------------------------

def sacked(plays):
    return mean(p.outcome == "sack" for p in plays)


def free(plays, who, by):
    return mean(any(e.kind == "rusher_free" and e.data["rusher"] == who and e.time < by for e in p.log.events) for p in plays)


def test_game_wrecker_ruins_plays_until_he_is_doubled():
    plain, armed = both(passes, {"RE": "Game Wrecker"}, ["curl_flat", "dagger"], ["cover_3", "cover_1"])
    assert free(armed, "RE", 2.0) > free(plain, "RE", 2.0) + 0.4
    assert mean(p.yards for p in armed) < mean(p.yards for p in plain) - 0.8
    _, doubled = both(passes, {"RE": "Game Wrecker"}, ["curl_flat", "dagger"], ["cover_3", "cover_1"], help_on="RE")
    assert free(doubled, "RE", 2.0) < free(armed, "RE", 2.0) - 0.3


def test_ghost_scares_zones_and_not_man():
    to = lambda plays: [p.yards for p in plays if p.target == "X"]
    plain, armed = both(passes, {"X": "Ghost"}, ["slant_flat", "dagger"], ["cover_3", "cover_2"])
    assert mean(to(armed)) > mean(to(plain)) + 2
    _, man = both(passes, {"X": "Ghost"}, ["slant_flat"], ["cover_1"])
    assert not any("X" in p.log.weapon_events for p in man)


def test_brick_wall_holds_for_three_seconds():
    _, armed = both(passes, {"LT": "Brick Wall"}, ["dagger"], ["cover_3"])
    assert free(armed, "RE", 2.95) < 0.02


def test_houdini_is_harder_to_sack():
    plain, armed = both(passes, {"QB": "Houdini"}, ["dagger", "four_verts"], ["cover_1_blitz", "fire_zone"])
    assert sacked(armed) < sacked(plain)


def test_ball_magnet_picks_off_more():
    picks = lambda plays: sum(e.kind == "interception" and e.data["player"] == "CB1" for p in plays for e in p.log.events)
    plain, armed = both(passes, {"CB1": "Ball Magnet"}, ["curl_flat", "smash", "four_verts"], ["cover_1", "cover_3"])
    assert picks(armed) > picks(plain) + 4


def test_mind_reader_never_bites():
    _, armed = both(passes, {"MLB": "Mind Reader"}, ["pa_crossers", "pa_flood"], ["cover_3"])
    assert not any(e.kind == "bit_on_fake" and e.data["player"] == "MLB" for p in armed for e in p.log.events)


def test_black_hole_is_better_against_inside_runs():
    plain, armed = both(runs, {"NT": "Black Hole"}, ["inside_zone", "power"], ["cover_3", "cover_1"])
    assert mean(min(p.yards, 25) for p in armed) < mean(min(p.yards, 25) for p in plain)


def test_thunderstrike_shakes_balls_loose():
    plain, armed = both(runs, {"SS": "Thunderstrike", "FS": "Thunderstrike"}, ["inside_zone", "outside_zone"], ["cover_3", "quarters"])
    assert sum(p.fumble for p in armed) > sum(p.fumble for p in plain) + 5


def test_domino_flattens_two():
    _, armed = both(runs, {"LG": "Domino"}, ["inside_zone"], ["cover_3"])
    assert 0.1 < mean(any(e.kind == "flattened" for e in p.log.events) for p in armed) < 0.7


# --- coaches --------------------------------------------------------------

def armed_team(name, **weapons):
    team = make_team(name, 1)
    roster = {id: replace(p, weapon=weapons[id].replace("_", " ")) if id in weapons else p for id, p in team.roster.items()}
    return replace(team, roster=roster, condition={})


def test_coaches_plan_around_weapons():
    game = GameSimulator(armed_team("Home", X="Ghost", LT="Brick_Wall"), armed_team("Away", LE="Game_Wrecker"), 1)
    ours, theirs = game.coaches
    s = GameState(down=1, distance=10.0, ball_on=40.0)
    man = lambda coach: mean(coach.call_defense(s).coverage in ("cover_1", "cover_1_blitz", "cover_0") for _ in range(150))
    assert man(theirs) > man(ours) + 0.2        # Ghost: play man
    assert theirs.stunts > 0.5 and ours.stunts == 0.2       # Brick Wall: run stunts
    helped = [c.help_on for c in (ours.call_offense(s) for _ in range(150)) if c.kind == "pass"]
    assert helped.count("LE") > 0.7 * len(helped)       # Game Wrecker: two men


def test_every_lineman_can_be_doubled():
    game = PassGame(1)
    for spot in FRONT_SPOTS:
        assert game.run("mesh", "cover_3", help_on=spot).log.end_reason


def test_puppet_master_changes_a_bad_call_and_only_he_can():
    plain = GameSimulator(make_team("Home", 1), make_team("Away", 1), 1)
    armed = GameSimulator(make_team("Home", 1), armed_team("Away", FS="Puppet_Master"), 1)
    s = GameState(offense=0, down=3, distance=8.0, ball_on=40.0)
    call = type("Call", (), {"name": "four_verts"})
    grid = armed.coaches[1].evaluator.grid(s, 36.0)["four_verts"]
    worst = DefenseCall(max(grid, key=grid.get))
    assert plain._adjust(s, call, worst) == (worst, None)
    better, who = armed._adjust(s, call, worst)
    assert who == "FS" and grid[better.coverage] < grid[worst.coverage]


# --- the league -----------------------------------------------------------

def held(league):
    return [(t.name, p) for t in league.teams.values() for p in t.players if p.weapon]


def test_weapons_land_where_they_land():
    leagues = [new_league(s) for s in range(8)]
    counts = [len(held(q)) for q in leagues]
    assert 28 < mean(counts) < 36
    for q in leagues:
        for _, p in held(q):
            assert group_of(p) in CATALOG.get(p.weapon).positions
    per_team = [sum(name == t for name, _ in held(q)) for q in leagues for t in q.teams]
    assert 0 in per_team and max(per_team) >= 3     # nobody evens it out


def test_an_old_league_gets_weapons_and_keeps_everything_else(tmp_path):
    league = new_league(5)
    league.pick("Boston")
    league.save(tmp_path / "league.json")
    data = json.loads((tmp_path / "league.json").read_text())
    data["version"] = 1
    for t in data["teams"]:
        for p in t["players"]:
            del p["weapon"]
    (tmp_path / "league.json").write_text(json.dumps(data))
    assert League.load(tmp_path / "league.json") == league      # the same ones, and still Boston


def test_arming_is_repeatable():
    a, b = new_league(6), new_league(6)
    arm(b.teams, 6)
    assert a == b


def test_a_whole_game_full_of_weapons():
    spots = {"QB": "Bullet_Time", "RB": "Freight_Train", "X": "Ghost", "Z": "Jet_Fuel", "H": "Moon_Boots", "LT": "Brick_Wall",
             "LG": "Domino", "RE": "Game_Wrecker", "NT": "Black_Hole", "DT": "No_Fly_Zone", "MLB": "Missile", "WLB": "Mind_Reader",
             "CB1": "Phantom", "CB2": "Eraser", "NB": "Ball_Magnet", "FS": "Puppet_Master", "SS": "Thunderstrike"}
    game = GameSimulator(armed_team("Home", **spots), armed_team("Away", **spots), 3, keep_frames=False).play_game()
    used = {w for p in game.plays if p.log for w in p.log.weapon_events.values()}
    assert game.final.phase == "over" and len(used) >= 14


def test_a_puppet_master_still_has_a_choice_in_the_last_seconds():
    """One play can be the whole game then. The other calls look endlessly better, and every chance used to become zero."""
    from footballsim.engine.playbook import COVERAGES
    from footballsim.game.coach import DefenseCall, weigh
    from footballsim.game.simulator import GameSimulator
    from footballsim.game.state import GameState
    from footballsim.league.league import new_league
    teams = list(new_league(3).teams.values())
    coach = GameSimulator(teams[0], teams[1], 1).coaches[1]
    for lead in (0, 17, 45, 70):
        for clock in (900.0, 200.0, 20.0, 1.0):
            for sign in (1, -1):
                score = (lead, 0) if sign > 0 else (0, lead)
                s = GameState(offense=0, quarter=4, clock=clock, score=score, down=2, distance=8.0, ball_on=45.0)
                for call in ("mesh", "inside_zone"):
                    assert coach.adjust(s, call, DefenseCall("cover_3", False, None)).coverage in COVERAGES
                assert coach.call_defense(s) and GameSimulator(teams[0], teams[1], 1).coaches[0].call_offense(s)
    # The very moment that once stopped a league: six points down, ten seconds left, on the two.
    s = GameState(offense=0, down=2, distance=2.41, ball_on=97.59, score=(24, 30), quarter=4, clock=10.3, running=True, timeouts=(0, 3), opening_kick=1)
    picked = {coach.adjust(s, "curl_flat", DefenseCall("cover_3", False, None)).coverage for _ in range(20)}
    assert "cover_3" not in picked
    chances = weigh({"a": 0.5, "b": 0.5, "c": 0.0}, {"a": -5000.0, "b": -5001.0, "c": 9000.0})
    assert chances["a"] > chances["b"] > 0 and chances["c"] == 0
    even = weigh({"a": 1.0, "b": 2.0}, {"a": 0.3, "b": 0.3})
    assert even == {"a": 1.0, "b": 2.0}
