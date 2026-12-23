"""The spring: contracts run out, and teams bid for players in rounds (diagrams 24 and 26)."""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..engine.players import Player
from .gms import KEEP, AIFrontOffice, TeamStrategy
from .money import RULES, MarketModel, make_contract, rookie_pay
from .office import NotAllowed, Office
from .talent import CARRIED, STARTERS, group_of, overall
from .talks import Agent, ContractOffer

if TYPE_CHECKING:
    from .league import League

PASSES = 4
SETTLES_FOR = (1.0, 0.93, 0.82, 0.65)       # of what he wants, round by round


@dataclass
class Bid:
    team: str
    player: int
    years: int
    pay: float
    guaranteed: float

    @property
    def offer(self) -> ContractOffer:
        return ContractOffer(self.years, self.pay, self.guaranteed)

    def first_hit(self, y: int) -> float:
        return make_contract(y, self.years, self.pay, self.guaranteed).cap_hit(y)


@dataclass
class FreeAgencyMarket:
    """Every team bids before any player decides."""
    round: int = 1
    bids: list[Bid] = field(default_factory=list)       # yours, for this round


def length_for(p: Player, rng: random.Random) -> int:
    if overall(p) < 68:
        return rng.choice((1, 1, 2))
    return max(1, min(5, (4 if p.age < 28 else 3 if p.age < 31 else 2 if p.age < 34 else 1) + rng.choice((-1, 0, 0, 1))))


# --- the first contracts --------------------------------------------------

def open_books(league: League) -> None:
    """Gives everyone in a league without contracts one, as if they had been signed over the last years."""
    rng = random.Random(f"contracts-{league.seed}")
    y = league.year
    rookies = {p.id for t in league.teams.values() for p in t.players if p.age <= 25 and rng.random() < 0.92}
    everyone = [p for t in league.teams.values() for p in t.players]
    cheap = {p.id: rookie_pay(overall(p) + rng.gauss(-2, 5)) for p in everyone if p.id in rookies}
    league.price_level = MarketModel.find_level((p for p in everyone if p.id not in rookies),
                                                0.88 * RULES.cap * len(league.teams) - sum(cheap.values()))
    market = MarketModel(league.price_level)
    for team in league.teams.values():
        pay = {p.id: cheap.get(p.id) or max(RULES.minimum, market.value(p, overall(p) + rng.gauss(0, 2.5)) * rng.uniform(0.85, 1.1))
               for p in team.players}
        length = {p.id: 4 if p.id in rookies else length_for(p, rng) for p in team.players}
        past = {p.id: min(3, max(0, p.age - 22)) if p.id in rookies else rng.randrange(length[p.id]) for p in team.players}
        safe = {p.id: min(0.6, max(0.0, 0.1 + (overall(p) - 65) * 0.018)) for p in team.players}
        def total() -> float:
            for p in team.players:
                league.contracts[p.id] = make_contract(y - past[p.id], length[p.id], pay[p.id], safe[p.id])
            return sum(league.contracts[p.id].cap_hit(y) for p in team.players)
        # Good teams pay for it. The ones that would be over have talked some of their men down.
        while total() > RULES.cap - 2:
            for id in pay:
                if id not in rookies:
                    pay[id] = max(RULES.minimum, pay[id] * 0.97)


# --- the offseason --------------------------------------------------------

def begin_offseason(league: League) -> None:
    """The old year closes. Computer teams keep whom they can, and everybody else without a deal is free."""
    ai = AIFrontOffice(Office(league))
    for team in ai.others():
        _keep_own(ai, team, random.Random(f"keep-{league.seed}-{league.year}-{team}"))
    office = ai.office
    left = {t: max(0.0, office.space(t)) for t in league.teams}
    league.close_year()
    y = league.year
    league.inbox, league.lineups, league.old_teams = [], {}, {}
    for name, team in league.teams.items():
        books = league.caps[name]
        books.rollover = min(RULES.most_rollover, left[name])
        books.dead = {k: v for k, v in books.dead.items() if k >= y}
        gone = [p for p in team.players if league.contracts[p.id].last < y]
        for p in gone:
            del league.contracts[p.id]
            league.old_teams[p.id] = name
        league.free_agents += gone
        ids = {p.id for p in gone}
        office._set(team, [p for p in team.players if p.id not in ids])
    # Prices follow the money that is there this year.
    league.market = FreeAgencyMarket()
    signed = [p for t in league.teams.values() for p in t.players]
    money = 0.93 * sum(RULES.cap + c.rollover - sum(v for k, v in c.dead.items() if k == y) for c in league.caps.values())
    money -= sum(league.contracts[p.id].cap_hit(y) for p in signed)
    spots = RULES.roster * len(league.teams) - len(signed)
    best = sorted(league.free_agents, key=lambda p: -MarketModel().value(p))[:max(1, spots)]
    fair = MarketModel.find_level(sorted(signed + best, key=lambda p: -MarketModel().value(p)),
                                  0.93 * RULES.cap * len(league.teams))
    # A rich spring makes players dearer, but teams remember what is normal.
    league.price_level = min(1.25 * fair, max(0.8 * fair, (fair + MarketModel.find_level(best, money)) / 2))
    ai = AIFrontOffice(office)
    for team in ai.others():
        while office.space(team) < 0 and ai.save_money(team):
            pass


def _keep_own(ai: AIFrontOffice, team: str, rng: random.Random) -> None:
    office, league = ai.office, ai.league
    y = league.year
    gm = league.gms[team]
    men = league.teams[team].players
    ending = [p for p in men if league.contracts[p.id].last == y]
    ending.sort(key=lambda p: -(office.market.value(p, ai.valuer.rating(team, p)) * ai.valuer._role(team, p, men)))
    for p in ending:
        role = ai.valuer._role(team, p, men)
        eager = 0.8 if role == 1 else 0.45 if role >= 0.5 else 0.25
        if ai.valuer.strategy(team) is TeamStrategy.REBUILD and p.age >= 30:
            eager -= 0.35
        if rng.random() > eager + (gm.personality.loyalty - 50) / 300:
            continue
        agent, years = Agent(office, p), length_for(p, rng)
        pay = agent.least(team, years) * (1.08 - gm.skill.negotiation / 1200)
        if pay > 1.12 * office.market.value(p, ai.valuer.rating(team, p)):
            continue
        hit = make_contract(y + 1, years, pay, agent.usual_guarantee).cap_hit(y + 1)
        coming = sum(league.contracts[q.id].last > y for q in league.teams[team].players)
        if office.space(team, y + 1) - hit > (RULES.roster - coming) * 1.3 + 8:
            office.extend(team, p, years, pay, agent.usual_guarantee)


def _place_bids(ai: AIFrontOffice, team: str, round: int, rng: random.Random) -> list[Bid]:
    office, league, valuer = ai.office, ai.league, ai.valuer
    men = league.teams[team].players
    ratings = {g: sorted((valuer.rating(team, p) for p in men if group_of(p) == g), reverse=True) for g in CARRIED}
    budget = office.space(team) - max(0, RULES.roster - len(men)) * 1.2 - 2
    wanted = []
    for p in league.free_agents:
        g = group_of(p)
        if len(ratings[g]) >= CARRIED[g] + (g not in ("QB", "K", "P")):
            continue
        r = valuer.rating(team, p)
        starter = ratings[g][STARTERS[g] - 1] if len(ratings[g]) >= STARTERS[g] else 50.0
        gain = office.market.value(p, r) - office.market.value(p, starter)
        if gain <= 0:
            depth = ratings[g][KEEP[g] - 1] if len(ratings[g]) >= KEEP[g] else 45.0
            gain = 0.15 * max(0.0, r - depth) if r > depth else 0.0
        if gain > 0.3:
            wanted.append((gain * rng.uniform(0.5, 1.5), p.id, p))
    bids: list[Bid] = []
    open_spots = RULES.roster + 1 - len(men)
    asked = {g: len(ratings[g]) - CARRIED[g] for g in CARRIED}
    for _, _, p in sorted(wanted, reverse=True):
        g = group_of(p)
        if len(bids) >= min(9, open_spots) or asked[g] >= 1:
            continue
        agent, years = Agent(office, p), length_for(p, rng)
        thinks = office.market.value(p, valuer.rating(team, p))
        pay = max(RULES.minimum, min(thinks * 1.12, agent.value * rng.uniform(0.92, 1.12)) * (1.0, 0.95, 0.85, 0.7)[round - 1])
        bid = Bid(team, p.id, years, round_up(pay), agent.usual_guarantee)
        if (hit := bid.first_hit(league.year)) <= budget:
            budget -= hit
            bids.append(bid)
            asked[g] += 1
    return bids


def round_up(pay: float) -> float:
    return round(pay + 0.049, 1)


def play_round(league: League) -> list[str]:
    """Collect offers, let the players choose. Returns what happened to your offers."""
    market = league.market
    rng = random.Random(f"market-{league.seed}-{league.year}-{market.round}")
    news, yours = [], market.bids
    market.bids = []
    for _ in range(PASSES):         # teams that lost out try for somebody else
        news += _collect_and_choose(league, yours, rng)
        yours = []
    AIFrontOffice(Office(league)).trade_week(rng)
    market.round += 1
    if market.round > RULES.market_rounds:
        finish(league, AIFrontOffice(Office(league)))
    return news


def _collect_and_choose(league: League, yours: list[Bid], rng: random.Random) -> list[str]:
    market, office = league.market, Office(league)
    ai = AIFrontOffice(office)
    bids: dict[int, list[Bid]] = {}
    for bid in yours + [b for t in ai.others() for b in _place_bids(ai, t, market.round, rng)]:
        bids.setdefault(bid.player, []).append(bid)
    free, news = {p.id: p for p in league.free_agents}, []
    for id in sorted(bids, key=lambda id: (-office.market.value(free[id]), id)):
        p = free[id]
        agent = Agent(office, p)
        # How far each goes beyond the least he would take from that team.
        scores = sorted(((agent.worth_to_him(b.offer) / agent.least(b.team, b.years), b.pay, b.team, b) for b in bids[id]),
                        key=lambda x: x[:3], reverse=True)
        mine = next((s for s in scores if s[2] == league.mine), None)
        winner = None
        for score, _, team, bid in scores:
            if score < SETTLES_FOR[market.round - 1] - 0.005:
                break
            try:
                office.sign(team, p, make_contract(league.year, bid.years, bid.pay, bid.guaranteed))
                winner = bid
                break
            except NotAllowed as no:
                if team == league.mine:
                    news.append(str(no.args[0]))
        if mine and winner is mine[3]:
            news.append(f"{p.name} signs with you for {winner.offer.text()}.")
        elif mine and winner:
            news.append(f"{p.name} chooses the {winner.team}, for {winner.offer.text()}.")
        elif mine:
            others = len(scores) - 1
            news.append(f"{p.name} waits for something better" + (
                f". {others} other team{'s are' if others > 1 else ' is'} interested." if others else "."))
    return news


def finish(league: League, ai: AIFrontOffice) -> None:
    """Computer teams fill up, and the new season can start."""
    league.market = None
    for team in ai.others():
        ai.settle(team)
    ai.pick_up()
    league.start_season()
