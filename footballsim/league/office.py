"""Every change to a roster goes through here, so the books, the depth chart and the history always agree."""
from __future__ import annotations

import random
from dataclasses import replace
from typing import TYPE_CHECKING

from ..engine.players import Player
from ..game.teams import Team
from .money import RULES, Contract, Leaving, MarketModel, cash
from .talent import NUMBERS, depth_chart, group_of, overall

if TYPE_CHECKING:
    from .league import League


class NotAllowed(KeyError):
    """The league does not permit it. The text says why."""


class Office:
    def __init__(self, league: League):
        self.league = league

    # --- looking things up ------------------------------------------------

    @property
    def year(self) -> int:
        return self.league.year

    @property
    def market(self) -> MarketModel:
        return MarketModel(self.league.price_level)

    @property
    def played(self) -> float:
        """How much of this year's regular season is over."""
        s = self.league.season
        return min(1.0, (s.week - 1) / 18) if s and s.year == self.year else 0.0

    @property
    def spring(self) -> bool:
        return self.league.market is not None

    def payroll(self, team: str, y: int) -> float:
        contracts = self.league.contracts
        return sum(contracts[p.id].cap_hit(y) for p in self.league.teams[team].players) + self.league.caps[team].dead.get(y, 0.0)

    def space(self, team: str, y: int | None = None) -> float:
        y = self.year if y is None else y
        return RULES.cap + (self.league.caps[team].rollover if y == self.year else 0.0) - self.payroll(team, y)

    def owner(self, player: Player) -> Team | None:
        return next((t for t in self.league.teams.values() if any(p.id == player.id for p in t.players)), None)

    def everybody(self) -> dict[int, Player]:
        return {p.id: p for men in (*(t.players for t in self.league.teams.values()), self.league.free_agents) for p in men}

    def find(self, text: str, among: list[Player] | None = None) -> Player:
        """By full name or any part of it."""
        men = list(self.everybody().values()) if among is None else among
        want = " ".join(text.lower().split())
        close = [p for p in men if p.name.lower() == want] or [p for p in men if want and want in p.name.lower()]
        if len(close) == 1:
            return close[0]
        if not close:
            raise KeyError(f"No player called {text!r}" + (" there." if among is not None else "."))
        names = ", ".join(f"{p.name} ({group_of(p)})" for p in close[:6])
        raise KeyError(f"{text!r} could be {names}{' and others' if len(close) > 6 else ''}. Give more of the name.")

    # --- history ----------------------------------------------------------

    def tell(self, text: str, *teams: str) -> None:
        s = self.league.season
        week = s.week if s and s.year == self.year else 0
        self.league.news.append([self.year, week, text, list(teams)])

    def _remember(self, team: Team) -> None:
        """Past games are played again from their seed, which needs the men who were there."""
        s = self.league.season
        if s is None or s.year != self.year or s.week == 1:
            return
        kept = self.league.lineups.setdefault(team.name, [])
        if not kept or kept[-1][0] < s.week - 1:
            kept.append([s.week - 1, [[p.id, p.number] for p in team.players]])

    def team_in_week(self, name: str, week: int) -> Team:
        team = self.league.teams[name]
        for last, men in self.league.lineups.get(name, []):
            if last >= week:
                known = self.everybody()
                players = [self._as_he_was(replace(known[id], number=n)) for id, n in men]
                return replace(team, players=players, roster=depth_chart(players), condition={})
        players = [self._as_he_was(p) for p in team.players]
        return replace(team, players=players, roster=depth_chart(players), condition={})

    def _as_he_was(self, player: Player) -> Player:
        """A Weapon he earned with this season was not there yet while it was played."""
        year, *_ = self.league.earned.get(player.id, [0])
        return replace(player, weapon=None) if self.league.season and year == self.league.season.year else player

    def _set(self, team: Team, men: list[Player]) -> None:
        self._remember(team)
        team.players = men
        team.roster = depth_chart(men)
        team.condition = {}
        team.__post_init__()

    def _numbered(self, team: Team, player: Player) -> Player:
        taken = {p.number for p in team.players if p.id != player.id}
        low, high = NUMBERS[group_of(player)]
        if player.number and player.number not in taken:
            return player
        free = [n for n in range(low, high + 1) if n not in taken] or [n for n in range(1, 100) if n not in taken]
        return replace(player, number=random.Random(f"{player.id}-{team.name}").choice(free) if free else 0)

    # --- moves ------------------------------------------------------------

    def sign(self, team: str, player: Player, contract: Contract) -> None:
        """A free agent joins."""
        t = self.league.teams[team]
        if all(p.id != player.id for p in self.league.free_agents):
            raise NotAllowed(f"{player.name} is not a free agent.")
        if self.just_cut(team, player):
            raise NotAllowed(f"You released {player.name} this year, so he will not come back before the spring.")
        if (over := contract.cap_hit(self.year) - self.space(team)) > 1e-6:
            raise NotAllowed(f"{player.name} would put the {team} {cash(over)} over the cap.")
        self.league.free_agents = [p for p in self.league.free_agents if p.id != player.id]
        self.league.contracts[player.id] = contract
        self._set(t, [*t.players, self._numbered(t, player)])
        n = len(contract.years)
        total = sum(contract.cap_hit(y) for y, _ in contract.ahead(self.year))
        self.tell(f"The {team} sign {group_of(player)} {player.name} ({overall(player):.0f}) for {n} year{'s' * (n > 1)}, "
                  f"{cash(total)} in all.", team)

    def cut_effect(self, player: Player) -> Leaving:
        return self.league.contracts[player.id].cut(self.year, self.played, self.spring)

    def cut(self, team: str, player: Player) -> Leaving:
        t = self.league.teams[team]
        effect = self.cut_effect(player)
        self.league.caps[team].add_dead(self.year, effect)
        del self.league.contracts[player.id]
        self._set(t, [p for p in t.players if p.id != player.id])
        self.league.free_agents.append(player)
        self.league.released[player.id] = (self.year, team)
        self.tell(f"The {team} release {group_of(player)} {player.name} ({overall(player):.0f}).", team)
        return effect

    def just_cut(self, team: str, player: Player) -> bool:
        """Otherwise a team could swap any deal for a cheap one."""
        return self.league.released.get(player.id) == (self.year, team)

    @property
    def trades_open(self) -> bool:
        s = self.league.season
        return s is None or s.year != self.year or s.week <= RULES.trade_deadline + 1

    def after_trade(self, team: str, sends: list[Player], gets: list[Player]) -> float:
        """This year's room, if it went through."""
        c, y = self.league.contracts, self.year
        out = sum(c[p.id].trade(y, self.played, self.spring)[0].saved for p in sends)
        return self.space(team) + out - sum(c[p.id].trade(y, self.played, self.spring)[1].cap_hit(y) for p in gets)

    def trade(self, one: str, sends: list[Player], two: str, gets: list[Player]) -> None:
        if not self.trades_open:
            raise NotAllowed(f"The trade deadline was after week {RULES.trade_deadline}. Trades open again in the spring.")
        for team, out, back in ((one, sends, gets), (two, gets, sends)):
            room = self.after_trade(team, out, back)
            if room < -1e-6 and room < self.space(team):
                raise NotAllowed(f"That trade would put the {team} {cash(-room)} over the cap.")
        for team, men in ((one, sends), (two, gets)):
            for p in men:
                leaving, self.league.contracts[p.id] = self.league.contracts[p.id].trade(self.year, self.played, self.spring)
                self.league.caps[team].add_dead(self.year, leaving)
        for team, out, back in ((one, sends, gets), (two, gets, sends)):
            t, gone = self.league.teams[team], {p.id for p in out}
            self._set(t, [p for p in t.players if p.id not in gone])
            for p in back:
                self._set(t, [*t.players, self._numbered(t, p)])
        say = lambda men: " and ".join(f"{group_of(p)} {p.name} ({overall(p):.0f})" for p in men) or "nothing"
        self.tell(f"The {one} trade {say(sends)} to the {two} for {say(gets)}.", one, two)

    def restructure(self, team: str, player: Player, amount: float | None = None) -> float:
        contract = self.league.contracts[player.id]
        most = contract.can_restructure(self.year, self.played)
        if most < 0.05:
            raise NotAllowed(f"{player.name}'s deal has nothing to move: it needs a later year and a salary above the minimum.")
        return contract.restructure(self.year, min(most, amount or most))

    def extend(self, team: str, player: Player, years: int, pay: float, guaranteed: float) -> None:
        contract = self.league.contracts[player.id]
        contract.extend(self.year, years, pay, guaranteed)
        self.tell(f"The {team} extend {group_of(player)} {player.name} ({overall(player):.0f}) through {contract.last}, "
                  f"for {cash(pay)} a year.", team)


class CapAdvisor:
    """Turns the books into plain sentences."""

    def __init__(self, office: Office):
        self.office = office

    def explain_cut(self, player: Player) -> str:
        e = self.office.cut_effect(player)
        text = (f"Cutting {player.name} saves {cash(e.saved)} this year" if e.saved > 0.05 else
                f"Cutting {player.name} saves nothing this year" if e.saved > -0.05 else
                f"Cutting {player.name} costs {cash(-e.saved)} more this year than keeping him")
        return text + (f", and {cash(e.later)} still counts next year." if e.later > 0.05 else ".")

    def ways_to_save(self, team: str, count: int = 5) -> list[tuple[float, str]]:
        """Biggest first."""
        office, out = self.office, []
        for p in office.league.teams[team].players:
            contract = office.league.contracts[p.id]
            if (saved := office.cut_effect(p).saved) > 1.5:
                out.append((saved, self.explain_cut(p)))
            most, n = contract.can_restructure(office.year, office.played), len(contract.ahead(office.year)[:RULES.bonus_years])
            if most * (1 - 1 / n) > 1.5:
                out.append((most * (1 - 1 / n), f"Restructuring {p.name} frees {cash(most * (1 - 1 / n))} this year "
                            f"and adds {cash(most / n)} to each of the next {n - 1}."))
        return sorted(out, key=lambda x: -x[0])[:count]

    def warn(self, team: str) -> str | None:
        office = self.office
        room = office.space(team, office.year + 1)
        if room < 0:
            return f"Careful: you already owe {cash(-room)} more than next year's cap."
        return None


def office_words(p: Player) -> str:
    return f"{group_of(p)} {p.name} ({overall(p):.0f})"
