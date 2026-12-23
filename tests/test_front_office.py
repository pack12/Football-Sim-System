"""Build step 7, the GM side: contracts, the cap, trades, talks and free agency. Games are quick random scores here."""
import argparse
import json
import random

import pytest

from footballsim.league import commands
from footballsim.league.gms import AIFrontOffice, AssetValuer
from footballsim.league.league import League, new_league, pack
from footballsim.league.market import begin_offseason, play_round
from footballsim.league.money import RULES, Contract, ContractYear, make_contract
from footballsim.league.office import NotAllowed, Office
from footballsim.league.page import pack_league
from footballsim.league.season import GameResult, Season
from footballsim.league.talent import group_of, overall, problems
from footballsim.league.talks import ContractOffer, Negotiation


@pytest.fixture
def league():
    made = new_league(3)
    made.pick("Boston")
    return made


ME = "Harbormen"


def scores(fixtures, week):
    rng, out = random.Random(week), []
    for f in fixtures:
        a, b = rng.randrange(40), rng.randrange(40)
        out.append(GameResult(week, f.home, f.away, a, b + (a == b), False, 1, f.round, {}))
    return out


def play(league, weeks=1):
    for _ in range(weeks):
        week = league.season.week
        league.season.add(scores(league.season.fixtures(week), week), league.places)


def audit(league):
    """Everybody is somewhere exactly once, and every computer team is legal."""
    office = Office(league)
    rostered = [p.id for t in league.teams.values() for p in t.players]
    everyone = rostered + [p.id for p in league.free_agents]
    assert len(everyone) == len(set(everyone)) and set(league.contracts) == set(rostered)
    for name, t in league.teams.items():
        assert len({p.number for p in t.players}) == len(t.players)
        if name != league.mine and not league.market:
            assert len(t.players) == 53 and not problems(t.players) and office.space(name) > -1e-6
    return len(everyone)


# --- contracts ------------------------------------------------------------

@pytest.mark.parametrize("years, pay, safe", [(1, 1.0, 0), (1, 12, 0.5), (3, 10, 0.4), (5, 55, 0.6), (4, 1.2, 1.0)])
def test_a_contract_adds_up(years, pay, safe):
    c = make_contract(2026, years, pay, safe)
    assert sum(c.cap_hit(y) for y in range(2026, 2026 + years)) == pytest.approx(pay * years)
    assert all(y.salary >= RULES.minimum - 1e-9 for y in c.years) and c.last == 2025 + years
    assert sum(y.guaranteed + y.bonus_share for y in c.years) == pytest.approx(pay * years * safe)
    assert c.cap_hit(2025) == c.cap_hit(2026 + years) == 0


def test_cutting_leaves_the_bonus_behind():
    deal = lambda: Contract(2026, [ContractYear(5, 3, 2), ContractYear(8, 0, 2), ContractYear(9, 0, 2)])
    summer, spring, half = deal().cut(2026, 0, False), deal().cut(2026, 0, True), deal().cut(2026, 0.8, False)
    assert (summer.now, summer.later, summer.saved) == (5, 4, 2)
    assert (spring.now, spring.later, spring.saved) == (9, 0, -2)
    assert half.now == pytest.approx(2 + 4)         # what he was already paid is more than the guarantee


def test_a_traded_salary_is_split_and_the_bonus_stays():
    c = Contract(2026, [ContractYear(10, 0, 2), ContractYear(12, 0, 2)])
    left, moved = c.trade(2026, 0.5, False)
    assert (left.now, left.later) == (7, 2) and moved.cap_hit(2026) == 5 and moved.cap_hit(2027) == 12
    again, third = moved.trade(2026, 0.75, False)
    assert again.now == pytest.approx(2.5) and third.cap_hit(2026) == pytest.approx(2.5)


def test_restructuring_moves_money_and_loses_none():
    c = make_contract(2026, 4, 20, 0.4)
    before = [c.cap_hit(y) for y in range(2026, 2030)]
    freed = c.restructure(2026, c.can_restructure(2026))
    after = [c.cap_hit(y) for y in range(2026, 2030)]
    assert sum(after) == pytest.approx(sum(before)) and before[0] - after[0] == pytest.approx(freed) and freed > 0
    assert make_contract(2026, 1, 20, 0.4).can_restructure(2026) == 0


# --- the league's books ---------------------------------------------------

def test_everyone_starts_with_a_contract_that_fits(league):
    assert audit(league) == 32 * 53 + len(league.free_agents)
    payrolls = [Office(league).payroll(t, 2026) for t in league.teams]
    assert max(payrolls) <= RULES.cap and min(payrolls) > 0.4 * RULES.cap
    assert max(overall(p) for p in league.free_agents) < 75


def test_an_old_league_keeps_its_rosters(league, tmp_path):
    path = tmp_path / "l.json"
    league.save(path)
    data = json.loads(path.read_text())
    old = {k: data[k] for k in ("seed", "year", "mine", "potential", "champions", "season", "teams")} | {"version": 3}
    path.write_text(json.dumps(old))
    loaded = League.load(path)
    assert loaded.mine == ME and loaded.contracts and loaded.free_agents
    assert [pack(p) for t in loaded.teams.values() for p in t.players] == [pack(p) for t in league.teams.values() for p in t.players]
    audit(loaded)


def test_everything_survives_saving(league, tmp_path):
    league.start_season()
    play(league, 3)
    ai, office = AIFrontOffice(Office(league)), Office(league)
    ai.trade_week(random.Random(1))
    office.cut(ME, league.teams[ME].players[-3])
    Negotiation(office, league.free_agents[0], ME).submit(ContractOffer(1, 1.0, 0))
    league.save(tmp_path / "l.json")
    assert League.load(tmp_path / "l.json") == league


def test_the_cap_is_a_wall(league):
    office = Office(league)
    man = max(league.free_agents, key=overall)
    with pytest.raises(NotAllowed, match="over the cap"):
        office.sign(ME, man, make_contract(2026, 1, office.space(ME) + 1, 0))
    office.sign(ME, man, make_contract(2026, 1, 1, 0))
    assert office.owner(man).name == ME
    office.cut(ME, man)
    with pytest.raises(NotAllowed, match="You released"):       # no swapping a deal for a cheaper one
        office.sign(ME, man, make_contract(2026, 1, 1, 0))
    audit(league)


# --- trades ---------------------------------------------------------------

def test_a_star_is_not_given_away(league):
    office, valuer = Office(league), AssetValuer(Office(league))
    mine = sorted(league.teams[ME].players, key=overall)
    for name, t in league.teams.items():
        if name == ME:
            continue
        star = max(t.players, key=lambda p: valuer.value(name, p, t.players))
        assert not valuer.judge(name, ME, [star], mine[:1]).yes
        assert not valuer.judge(name, ME, [star], mine[:6]).yes      # nor for a pile of spare parts
    assert office.trades_open


def test_a_generous_offer_is_taken_and_moves_everybody(league):
    office, valuer = Office(league), AssetValuer(Office(league))
    me = league.teams[ME].players
    gem = max((p for p in me if p.age < 26 and group_of(p) not in ("K", "P")), key=lambda p: valuer.value(ME, p, me))
    takers = [(n, p) for n, t in league.teams.items() if n != ME for p in t.players[10:20]
              if group_of(p) not in ("K", "P", "QB") and valuer.judge(n, ME, [p], [gem]).yes]
    assert takers
    other, back = takers[0]
    office.trade(ME, [gem], other, [back])
    assert office.owner(gem).name == other and office.owner(back).name == ME
    AIFrontOffice(office).settle(other)
    audit(league)


def test_the_deadline(league):
    league.start_season()
    play(league, RULES.trade_deadline)
    assert Office(league).trades_open
    play(league)
    with pytest.raises(NotAllowed, match="deadline"):
        a, b = league.teams[ME].players[0], league.teams["Gale"].players[0]
        Office(league).trade(ME, [a], "Gale", [b])


def test_past_games_remember_who_was_there(league):
    league.start_season()
    office, before = Office(league), list(league.teams[ME].players)
    play(league, 2)
    office.cut(ME, before[-1])
    play(league, 2)
    office.cut(ME, before[-2])
    now = league.teams[ME].players
    assert office.team_in_week(ME, 1).players == office.team_in_week(ME, 2).players == before
    assert office.team_in_week(ME, 3).players == office.team_in_week(ME, 4).players == before[:-1]
    assert office.team_in_week(ME, 5).players == now == before[:-2]


# --- talks ----------------------------------------------------------------

def test_talks_end_after_too_many_low_offers(league):
    office = Office(league)
    man = max(league.free_agents, key=lambda p: office.market.value(p))
    asked = Negotiation(office, man, ME).agent.asks(ME, 2)
    assert asked > 1.5
    replies = [Negotiation(office, man, ME).submit(ContractOffer(2, asked * 0.8, 0.2)) for _ in range(4)]
    assert not any(r.accepted for r in replies) and replies[-1].over
    assert not Negotiation(office, man, ME).submit(ContractOffer(2, 50, 1)).accepted


def test_what_he_asks_is_enough_and_money_helps(league):
    office = Office(league)
    for man in league.free_agents[:40]:
        talks = Negotiation(office, man, ME)
        for years in (1, 3):
            assert talks.submit(ContractOffer(years, talks.agent.asks(ME, years), talks.agent.usual_guarantee)).accepted
        assert talks.agent.worth_to_him(ContractOffer(2, 5, 0.8)) > talks.agent.worth_to_him(ContractOffer(2, 5, 0.1))


# --- the year -------------------------------------------------------------

def test_two_years_go_by_and_every_team_stays_legal(league):
    league.mine = None
    league.start_season()
    for year in (2026, 2027):
        while not league.season.over:
            play(league)
            ai = AIFrontOffice(Office(league))
            ai.pick_up()
            if league.season.week in (2, 6, 9):
                ai.trade_week(random.Random(league.season.week))
        audit(league)
        begin_offseason(league)
        assert league.year == year + 1 and all(c.last > year for c in league.contracts.values())
        while league.market:
            play_round(league)
        audit(league)
        assert league.season.year == year + 1
    assert [y for y, _ in league.champions] == [2026, 2027]


@pytest.fixture
def folder(league, tmp_path, monkeypatch):
    league.save(tmp_path / "league.json")
    monkeypatch.setattr(commands, "PAGE", tmp_path / "league.html")
    monkeypatch.setattr(commands, "play_week", lambda teams, fixtures, seed, year, watch, page, story=None:
                        scores(Season(year, fixtures).fixtures(fixtures[0].week), fixtures[0].week))
    return tmp_path


def do(folder, command, capsys, **more):
    wanted = dict(team=None, position=None, player=None, years=1, pay=None, guaranteed=None, amount=None, send=None,
                  get=None, number=None, yes=False, weeks=1, rest=False, spoil=False, again=False, out=folder / "g.html")
    said = commands.run(argparse.Namespace(command=command, file=folder / "league.json", **wanted | more))
    return (said or "") + capsys.readouterr().out


def test_a_gm_year_by_command(folder, capsys):
    load = lambda: League.load(folder / "league.json")
    before = (folder / "league.json").read_text()
    man = max((p for p in load().teams[ME].players if load().contracts[p.id].last == 2026), key=overall)
    assert "Space" in do(folder, "cap", capsys) and "asks" in do(folder, "free-agents", capsys, position="qb")
    assert "saves" in do(folder, "cut", capsys, player=man.name)
    assert (folder / "league.json").read_text() == before      # looking changes nothing
    assert "is not on your team" in do(folder, "cut", capsys, player=load().teams["Gale"].players[0].name)
    assert "released" in do(folder, "cut", capsys, player=man.name, yes=True)
    assert "You already have" not in do(folder, "fill", capsys) and len(load().teams[ME].players) == 53
    assert "deals end now" in do(folder, "next", capsys, rest=True, spoil=True)
    assert "deals end now" in do(folder, "season", capsys)
    assert "spring of 2027" in do(folder, "season", capsys, again=True)
    # Bid high on the best free agent there is room for.
    league = load()
    office = Office(league)
    star = max((p for p in league.free_agents if office.market.value(p) < 0.3 * office.space(ME)), key=overall)
    said = do(folder, "offer", capsys, player=star.name, years=3, pay=round(2 * office.market.value(star), 1))
    assert "has your offer" in said and load().market.bids
    assert f"{star.name} signs with you" in do(folder, "next", capsys)
    do(folder, "next", capsys, weeks=3)
    assert load().market is None and load().season.year == 2027
    if "not ready" in do(folder, "next", capsys):
        do(folder, "fill", capsys)
        assert "week 2" in do(folder, "next", capsys)
    audit(load())


def test_you_cannot_play_without_a_team(folder, capsys):
    league = League.load(folder / "league.json")
    kicker = next(p for p in league.teams[ME].players if group_of(p) == "K")
    do(folder, "cut", capsys, player=kicker.name, yes=True)
    assert "needs 1 at K" in do(folder, "next", capsys)
    do(folder, "fill", capsys)
    assert "Next is week 2" in do(folder, "next", capsys)


def test_the_page_shows_the_front_office(league):
    data = pack_league(league)
    assert data["office"]["free"] and data["office"]["asks"] and len(data["office"]["save"]) > 0
    assert all(m["until"] >= 2026 and m["hit"] >= 0.5 for t in data["teams"] for m in t["men"])
    assert "potential" not in json.dumps(data)
