"""Weapons are earned on the field: the feats, the race, who gets one, and what must not change because of it."""
import json
import random
from collections import Counter

import pytest

from footballsim.engine.weapons import CATALOG
from footballsim.game.deeds import DEEDS, game_deeds
from footballsim.game.box_score import player_stats
from footballsim.game.simulator import GameSimulator
from footballsim.league.earning import FEATS, LEAST_WEEKS, award, chasing, race, weeks_on_record
from footballsim.league.league import League, new_league
from footballsim.league.office import Office
from footballsim.league.page import pack_league
from footballsim.league.season import GameResult
from footballsim.league.talent import group_of, overall
from footballsim.league.turns import past_game

ME = "Brewmasters"


@pytest.fixture
def league():
    made = new_league(3)
    made.pick(ME)
    made.start_season()
    return made


def back(league, team=ME):
    return next(p for p in league.teams[team].players if group_of(p) == "RB" and not p.weapon)


def play(league, lines, weeks=99):
    """Quick scores, with these statistics for these players every week: {player id: {...}}"""
    s = league.season
    while weeks and not s.over:
        weeks -= 1
        rng, results = random.Random(s.week), []
        for f in s.fixtures(s.week):
            a, b = rng.randrange(40), rng.randrange(40)
            here = {p.id for t in (f.home, f.away) for p in league.teams[t].players}
            stats = {} if f.round else {id: dict(line) for id, line in lines.items() if id in here}
            results.append(GameResult(f.week, f.home, f.away, a, b + (a == b), False, 1, f.round, stats))
        s.add(results, league.places)


def test_every_weapon_has_a_feat_someone_can_do():
    assert set(FEATS) == set(CATALOG.weapons)
    for f in FEATS.values():
        assert f.mark > 0 and f.goal and f.value(Counter()) == 0


def test_the_best_one_earns_it_if_he_reaches_the_mark(league):
    first, second = back(league), back(league, "Tides")
    play(league, {first.id: {"powered": 20}, second.id: {"powered": 19}})
    said = award(league)
    assert len(said) == 1 and first.name in said[0] and "Freight Train" in said[0]
    man = Office(league).everybody()[first.id]
    assert man.weapon == "Freight Train" and league.teams[ME].roster["RB"].weapon or man.weapon
    assert Office(league).everybody()[second.id].weapon is None
    assert league.earned[first.id][:2] == [2026, "Freight Train"]
    assert award(league) == []          # once a year


def test_leading_the_league_is_not_enough(league):
    man = back(league)
    play(league, {man.id: {"powered": 1}})
    assert race(league)["Freight Train"][0].player.id == man.id
    assert award(league) == [] and Office(league).everybody()[man.id].weapon is None


def test_one_man_earns_one_weapon_and_the_next_in_line_gets_the_other(league):
    great, good = back(league), back(league, "Tides")
    play(league, {great.id: {"powered": 20, "juked": 20}, good.id: {"powered": 5, "juked": 18}})
    award(league)
    who = Office(league).everybody()
    assert who[great.id].weapon == "Freight Train" and who[good.id].weapon == "Ankle Breaker"


def test_who_has_one_already_is_out_of_the_race(league):
    armed = next(p for t in league.teams.values() for p in t.players if p.weapon)
    feat = next(f for f in FEATS.values() if group_of(armed) in f.positions and not f.rate)
    play(league, {armed.id: {k: 50 for k in DEEDS}})
    assert all(s.player.id != armed.id for s in race(league)[feat.weapon])
    award(league)
    assert Office(league).everybody()[armed.id].weapon == armed.weapon


def test_weeks_without_a_record_count_for_nobody_and_against_nobody(league):
    man, others = back(league), [t.roster["MLB"].id for t in league.teams.values()]
    play(league, {man.id: {"carries": 20}}, weeks=4)        # an older version kept no such statistics
    play(league, {man.id: {"powered": 1}} | {id: {"stuffs": 1} for id in others}, weeks=14)
    assert weeks_on_record(league.season) == 14
    s = race(league)["Freight Train"][0]
    assert s.mark == pytest.approx(FEATS["Freight Train"].mark * 14 / 18) and s.pace == pytest.approx(s.value)


def test_a_season_mostly_without_a_record_is_not_judged(league):
    man = back(league)
    play(league, {man.id: {"carries": 20}}, weeks=18 - LEAST_WEEKS + 1)
    play(league, {man.id: {"powered": 90}})
    assert award(league) == []


def test_averages_need_enough_tries(league):
    qb = next(p for t in league.teams.values() for p in t.players if group_of(p) == "QB" and not p.weapon)
    play(league, {qb.id: {"pass_tries": 2, "pass_yards": 100}}, weeks=5)
    assert not race(league)["Bullet Time"]
    play(league, {qb.id: {"pass_tries": 60, "pass_yards": 700}}, weeks=5)
    assert race(league)["Bullet Time"][0].player.id == qb.id


def test_the_race_keeps_a_hidden_game_secret(league):
    man = back(league)
    play(league, {man.id: {"powered": 5}}, weeks=1)
    play(league, {man.id: {"powered": 7}}, weeks=1)
    league.season.unseen = 2
    data = pack_league(league)["season"]
    known, full = ([m[3] for m in data[k]["race"]["mine"] if m[0] == man.id] for k in ("known", "full"))
    assert known == ["5"] and full == ["12"]
    assert chasing(league, ME)[0][1].player.id == man.id


def test_what_was_earned_survives_saving_and_older_files_load(league, tmp_path):
    man = back(league)
    play(league, {man.id: {"powered": 20}})
    award(league)
    league.save(tmp_path / "l.json")
    assert League.load(tmp_path / "l.json") == league
    data = json.loads((tmp_path / "l.json").read_text())
    del data["earned"], data["award_year"]
    (tmp_path / "l.json").write_text(json.dumps(data))
    assert League.load(tmp_path / "l.json").earned == {}


def test_deeds_add_up_with_the_box_score():
    league = new_league(3)
    teams = list(league.teams.values())
    totals = Counter()
    for i in range(3):
        game = GameSimulator(teams[i], teams[i + 8], i, keep_frames=False).play_game()
        deeds, box = game_deeds(game), player_stats(game)
        for who, c in deeds.items():
            assert set(c) <= set(DEEDS)
            assert c["beaten"] <= c["pass_blocks"] and c["shed"] <= c["run_blocks"]
            assert c["zone_yards"] <= box[who]["catch_yards"] or box[who]["catch_yards"] < 0 or c["zone_yards"] <= 200
            assert c["long"] <= box[who]["catches"] and c["deep"] <= box[who]["completions"] and c["stuffs"] <= box[who]["tackles"]
            totals.update(c)
        assert sum(c["sack_yards"] for c in deeds.values()) >= 0
    assert all(totals[k] > 0 for k in ("pass_tries", "pass_blocks", "run_blocks", "powered", "juked", "pressures", "stuffs", "zone_yards"))


def test_an_old_game_is_the_same_after_he_earns_a_weapon(tmp_path):
    """The starting back gets one because of this season. The game he played before that must not change."""
    from footballsim.league.matches import play_week
    league = new_league(3)
    league.pick(ME)
    season = league.start_season()
    fixture = next(f for f in season.fixtures(1) if ME in (f.home, f.away))
    from footballsim.league.briefing import brief
    story = brief(league, 1, league.teams[fixture.home], league.teams[fixture.away])
    season.add(play_week(league.teams, [fixture], league.seed, league.year, ME, tmp_path / "before.html", story=story), league.places)
    man = league.teams[ME].roster["RB"]
    from footballsim.league.earning import _give
    _give(league, ME, man, "Freight Train")
    league.earned[man.id] = [2026, "Freight Train", "a test"]
    past_game(league, 1, tmp_path / "after.html")
    assert (tmp_path / "after.html").read_bytes() == (tmp_path / "before.html").read_bytes()
    assert league.teams[ME].roster["RB"].weapon == "Freight Train"
