"""Contracts and the salary cap (diagrams 17 and 22). All money is in millions of dollars."""
from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, field

from ..engine.players import Player
from .talent import group_of, overall


@dataclass(frozen=True)
class LeagueRules:
    """What the league decides, kept as data because it changes."""
    cap: float = 300.0          # about the NFL's for 2026
    minimum: float = 1.0        # the least a player earns in a year
    roster: int = 53
    longest_deal: int = 5
    bonus_years: int = 5        # a signing bonus is spread over at most this many
    trade_deadline: int = 9     # the last week after which teams can still trade
    market_rounds: int = 4
    most_rollover: float = 40.0


RULES = LeagueRules()


def cash(amount: float) -> str:
    return f"{'-' if amount < -0.05 else ''}${abs(amount):.1f}M"


@dataclass
class ContractYear:
    salary: float
    guaranteed: float = 0.0     # the part of the salary he gets even if he is cut
    bonus_share: float = 0.0


@dataclass
class Leaving:
    """What it costs the old team when somebody goes."""
    now: float
    later: float
    saved: float                # this year


@dataclass
class Contract:
    first: int                  # calendar year
    years: list[ContractYear]
    # A player who joins during a season is only paid by his new team from then on.
    joined_year: int = 0
    joined: float = 0.0         # how much of that season was already over

    @property
    def last(self) -> int:
        return self.first + len(self.years) - 1

    def year(self, y: int) -> ContractYear | None:
        return self.years[y - self.first] if self.first <= y <= self.last else None

    def _missed(self, y: int) -> float:
        return self.joined if y == self.joined_year else 0.0

    def cap_hit(self, y: int) -> float:
        c = self.year(y)
        return c.salary * (1 - self._missed(y)) + c.bonus_share if c else 0.0

    def ahead(self, y: int) -> list[tuple[int, ContractYear]]:
        """This year and every later one."""
        return [(x, self.year(x)) for x in range(max(y, self.first), self.last + 1)]

    def _leave(self, y: int, played: float, at_once: bool, keep_guarantees: bool) -> Leaving:
        c, missed = self.year(y), self._missed(y)
        paid = c.salary * max(0.0, played - missed)
        if keep_guarantees:
            paid = max(paid, c.guaranteed * (1 - missed))
        now = c.bonus_share + paid
        later = sum(x.bonus_share + (x.guaranteed if keep_guarantees else 0) for n, x in self.ahead(y) if n > y)
        if at_once:
            now, later = now + later, 0.0
        return Leaving(now, later, self.cap_hit(y) - now)

    def cut(self, y: int, played: float, at_once: bool) -> Leaving:
        """`at_once`: in the spring all that is left of the bonus counts now, and later on next year's part waits."""
        return self._leave(y, played, at_once, True)

    def trade(self, y: int, played: float, at_once: bool) -> tuple[Leaving, Contract]:
        """The bonus was paid by the old team, so its shares stay there. The salaries go with him."""
        moved = Contract(y, [ContractYear(c.salary, c.guaranteed) for _, c in self.ahead(y)], y, max(played, self._missed(y)))
        return self._leave(y, played, at_once, False), moved

    def can_restructure(self, y: int, played: float = 0.0) -> float:
        """How much of this year's salary could become a bonus."""
        c = self.year(y)
        return max(0.0, c.salary * (1 - max(played, self._missed(y))) - RULES.minimum) if c and self.last > y else 0.0

    def restructure(self, y: int, amount: float) -> float:
        """He gets the same money, now, and the cap counts it over the rest of the deal. Returns what that frees this year."""
        c, years = self.year(y), self.ahead(y)[:RULES.bonus_years]
        c.salary -= amount / (1 - self._missed(y))
        c.guaranteed = min(c.guaranteed, c.salary)
        for _, x in years:
            x.bonus_share += amount / len(years)
        return amount * (1 - 1 / len(years))

    def extend(self, y: int, years: int, pay: float, guaranteed: float) -> None:
        """New years after the ones he has. The new bonus counts from today."""
        extra = make_contract(self.last + 1, years, pay, guaranteed)
        bonus = sum(c.bonus_share for c in extra.years)
        for c in extra.years:
            c.bonus_share = 0.0
        self.years += extra.years
        spread = self.ahead(y)[:RULES.bonus_years]
        for _, c in spread:
            c.bonus_share += bonus / len(spread)


def make_contract(first: int, years: int, pay: float, guaranteed: float, joined: float = 0.0) -> Contract:
    """`pay` a year on average, of which the share `guaranteed` is safe. Most of that is a signing bonus.
    Salaries rise, so a deal is cheapest in its first year."""
    pay = max(pay, RULES.minimum)
    total, safe = pay * years, pay * years * guaranteed
    bonus = min(0.6 * safe, total - RULES.minimum * years) if years > 1 else 0.0
    spread = min(years, RULES.bonus_years)
    spare = total - bonus - RULES.minimum * years
    weights = [0.7 + 0.6 * i / max(1, years - 1) for i in range(years)]
    left, out = safe - bonus, []
    for i, w in enumerate(weights):
        salary = RULES.minimum + spare * w / sum(weights)
        g = min(salary, max(0.0, left))
        left -= g
        out.append(ContractYear(salary, g, bonus / spread if i < spread else 0.0))
    return Contract(first, out, first if joined else 0, joined)


@dataclass
class SalaryCap:
    """A team's own numbers. The deals themselves are in League.contracts."""
    rollover: float = 0.0                                   # unused room from last year
    dead: dict[int, float] = field(default_factory=dict)    # year -> money for players who are gone

    def add_dead(self, y: int, leaving: Leaving) -> None:
        for year, amount in ((y, leaving.now), (y + 1, leaving.later)):
            if amount > 1e-9:
                self.dead[year] = self.dead.get(year, 0.0) + amount


# --- what players are worth -----------------------------------------------

# A year of an average starter (75), and of one of the best (93).
PRICES = {"QB": (24, 58), "RB": (6, 19), "WR": (13, 40), "TE": (7, 18), "OL": (11, 27), "EDGE": (14, 44), "DT": (10, 30),
          "LB": (8, 20), "CB": (10, 30), "S": (8, 24), "K": (4, 7), "P": (2.5, 4)}
PEAK_ENDS = {"QB": 34, "K": 40, "P": 40, "OL": 31, "RB": 26}


class MarketModel:
    """`level` is how much money the league has for its players: 1 means the prices above."""

    def __init__(self, level: float = 1.0):
        self.level = level

    def value(self, player: Player, rating: float | None = None, age: int | None = None) -> float:
        group = group_of(player)
        average, best = PRICES[group]
        above = (overall(player) if rating is None else rating) - 75
        rate = math.log((best - 1) / (average - 1)) / 18 if above > 0 else 0.14
        old = max(0, (player.age if age is None else age) - PEAK_ENDS.get(group, 29))
        extra = (average - 1) * math.exp(rate * above) * 0.93 ** old * (1.15 if player.weapon else 1.0)
        return RULES.minimum + extra * self.level

    @staticmethod
    def find_level(players: Iterable[Player], money: float) -> float:
        """Prices settle where the money meets the players."""
        men = sorted((MarketModel().value(p) - RULES.minimum for p in players), reverse=True)
        return min(1.5, max(0.4, (money - RULES.minimum * len(men)) / max(1.0, sum(men))))


def rookie_pay(quality: float) -> float:
    """Set by where he was drafted, so stars on their first deal are bargains."""
    return RULES.minimum + 9 * min(1.0, max(0.0, (quality - 68) / 25)) ** 1.5
