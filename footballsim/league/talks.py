"""Agents: what a player asks for, and how he answers (diagram 22)."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

from ..engine.players import Player
from .money import RULES, cash
from .office import Office
from .talent import STARTERS, group_of, overall

ROUNDS_OF_TALKS = 3


@dataclass(frozen=True)
class Wishes:
    """What matters to him besides money, 0 to 100, and how hard his agent is."""
    winning: int
    loyalty: int
    playing: int
    toughness: int

    def text(self) -> str:
        name, most = max((("wants to win", self.winning), ("is loyal", self.loyalty), ("wants to start", self.playing)),
                         key=lambda x: x[1])
        return (name if most > 60 else "mostly cares about money") + (", and has a tough agent" if self.toughness > 65 else "")


def wishes(seed: int, player: Player) -> Wishes:
    rng = random.Random(f"wishes-{seed}-{player.id}")
    return Wishes(*(round(min(98, max(2, rng.gauss(50, 20)))) for _ in range(4)))


@dataclass(frozen=True)
class ContractOffer:
    years: int
    pay: float              # a year, on average
    guaranteed: float       # share of the whole deal, 0 to 1

    def problem(self) -> str | None:
        if not 1 <= self.years <= RULES.longest_deal:
            return f"A deal lasts 1 to {RULES.longest_deal} years."
        if self.pay < RULES.minimum:
            return f"Nobody can be paid less than {cash(RULES.minimum)} a year."
        if not 0 <= self.guaranteed <= 1:
            return "The guaranteed part is between 0 and 100 percent."
        return None

    def text(self) -> str:
        return f"{self.years} year{'s' * (self.years > 1)} at {cash(self.pay)} a year, {self.guaranteed:.0%} guaranteed"


class Agent:
    def __init__(self, office: Office, player: Player):
        self.office, self.player = office, player
        self.wishes = wishes(office.league.seed, player)
        self.value = office.market.value(player)

    @property
    def usual_guarantee(self) -> float:
        """Better players get more of their money for certain."""
        return min(0.6, max(0.0, 0.1 + (overall(self.player) - 65) * 0.018))

    def least(self, team: str, years: int) -> float:
        """The lowest yearly pay he would take from this team, at the usual guarantee. Never shown."""
        league, p, w = self.office.league, self.player, self.wishes
        price = 1 + (w.toughness - 50) / 500
        better = sum(league.strength(league.teams[team])) - 150
        price -= max(-0.08, min(0.08, better * w.winning / 100 * 0.02))
        if league.old_teams.get(p.id) == team or any(q.id == p.id for q in league.teams[team].players):
            price -= w.loyalty / 100 * 0.12
        group = group_of(p)
        ahead = sum(overall(q) > overall(p) for q in league.teams[team].players if group_of(q) == group and q.id != p.id)
        price += w.playing / 100 * (-0.04 if ahead < STARTERS[group] else 0.06)
        if p.age < 30 and years == 1:
            price += 0.08           # he wants to be safe
        if p.id in {q.id for q in league.free_agents} and not self.office.spring:
            price *= 0.7            # everybody else has a team by now
        return max(RULES.minimum, self.value * price)

    def asks(self, team: str, years: int) -> float:
        """What he says he wants, which leaves room to talk."""
        least = self.least(team, years)
        wanted = least if least <= RULES.minimum + 0.2 else least * (1.06 + self.wishes.toughness / 1000)
        return math.ceil(wanted * 10 - 1e-6) / 10       # never below what he would take

    def worth_to_him(self, offer: ContractOffer) -> float:
        """Its yearly pay, had it come with the usual guarantee."""
        return offer.pay * (1 + 0.35 * (offer.guaranteed - self.usual_guarantee))


@dataclass(frozen=True)
class Response:
    accepted: bool
    text: str
    over: bool = False      # he will not talk again this year


class Negotiation:
    """About one player. How often you may still try is kept by the league."""

    def __init__(self, office: Office, player: Player, team: str):
        self.agent, self.team, self.player = Agent(office, player), team, player
        year, left = office.league.talks.get(player.id, (0, 0))
        self.rounds_left = left if year == office.year else ROUNDS_OF_TALKS
        self.office = office

    def submit(self, offer: ContractOffer) -> Response:
        if self.rounds_left <= 0:
            return Response(False, f"{self.player.name}'s agent is not taking your calls this year.", True)
        least = self.agent.least(self.team, offer.years)
        good = self.agent.worth_to_him(offer) / least
        if good >= 0.995 or offer.pay <= RULES.minimum >= least:
            return Response(True, f"{self.player.name} accepts: {offer.text()}.")
        self.rounds_left -= 2 if good < 0.7 else 1
        self.office.league.talks[self.player.id] = (self.office.year, self.rounds_left)
        if self.rounds_left <= 0:
            return Response(False, f"{self.player.name}'s agent ends the talks. You can try again next year.", True)
        asked = self.agent.asks(self.team, offer.years)
        # He comes toward you a little each time, but never below what he needs.
        counter = max(least, asked - (asked - least) * 0.4 * (ROUNDS_OF_TALKS - self.rounds_left))
        mood = "is insulted" if good < 0.7 else "says no" if good < 0.9 else "is close"
        return Response(False, f"{self.player.name}'s agent {mood}, and asks for {cash(counter + 0.05)} a year with "
                        f"{self.agent.usual_guarantee:.0%} guaranteed. {self.rounds_left} more "
                        f"tr{'y' if self.rounds_left == 1 else 'ies'}.")
