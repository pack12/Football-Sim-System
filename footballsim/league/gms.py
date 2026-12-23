"""The other 31 front offices: what they think players are worth, and what they do about it (diagram 18)."""
from __future__ import annotations

import random
from dataclasses import dataclass
from enum import Enum
from statistics import mean, pstdev
from typing import TYPE_CHECKING

from ..engine.players import Player
from .money import RULES, Contract, make_contract
from .office import NotAllowed, Office
from .talks import Agent
from .talent import CARRIED, STARTERS, group_of, overall

if TYPE_CHECKING:
    from .league import League


@dataclass(frozen=True)
class GMSkill:
    talent_judgment: int
    negotiation: int
    cap_management: int


@dataclass(frozen=True)
class GMPersonality:
    win_now: int
    trade_appetite: int
    risk_tolerance: int
    loyalty: int


@dataclass(frozen=True)
class GeneralManager:
    name: str
    skill: GMSkill
    personality: GMPersonality


def make_gm(name: str, rng: random.Random) -> GeneralManager:
    roll = lambda: round(min(95, max(5, rng.gauss(50, 18))))
    return GeneralManager(name, GMSkill(roll(), roll(), roll()), GMPersonality(roll(), roll(), roll(), roll()))


class TeamStrategy(Enum):
    CONTEND = "going for it"
    RETOOL = "staying in the race"
    REBUILD = "rebuilding"


# What this year and the next ones count for.
HORIZON = {TeamStrategy.CONTEND: (1.2, 0.8, 0.55, 0.4, 0.3), TeamStrategy.RETOOL: (1.0, 0.85, 0.7, 0.55, 0.4),
           TeamStrategy.REBUILD: (0.55, 0.9, 0.95, 0.85, 0.7)}
# The fewest of each that a computer team keeps.
KEEP = {"QB": 2, "RB": 2, "WR": 5, "TE": 2, "OL": 8, "EDGE": 4, "DT": 4, "LB": 4, "CB": 5, "S": 3, "K": 1, "P": 1}
CHEAP = 3.0         # the most that `fill` pays anyone, in millions
EMPTY = 50.0        # how good the man is that a team without one would have to play


@dataclass(frozen=True)
class Answer:
    yes: bool
    gap: float          # how much more they want, in millions of value; below zero they are happy
    why: str


class AssetValuer:
    """Sees players the way one GM does: with that GM's mistakes, and that team's plans."""

    def __init__(self, office: Office):
        self.office = office
        self.market = office.market
        self._seen: dict[tuple[str, int], float] = {}
        self._plans: dict[str, TeamStrategy] = {}

    def rating(self, team: str, player: Player) -> float:
        """Nobody in a front office knows the true rating (design rule 8). They know their own men better."""
        league = self.office.league
        if (team, player.id) not in self._seen:
            if team == league.mine:
                error = 0.0         # you are shown the real numbers until scouting exists
            else:
                sharp = league.gms[team].skill.talent_judgment
                error = 0.7 * random.Random(f"eye-{league.seed}-{league.year}-{team}-{player.id}").gauss(0, 3.6 - 0.025 * sharp)
                if any(p.id == player.id for p in league.teams[team].players):
                    error /= 3
            self._seen[team, player.id] = overall(player) + error
        return self._seen[team, player.id]

    def strategy(self, team: str) -> TeamStrategy:
        if team not in self._plans:
            league = self.office.league
            strengths = {n: sum(league.strength(t)) for n, t in league.teams.items()}
            score = (strengths[team] - mean(strengths.values())) / (pstdev(strengths.values()) or 1)
            s = league.season
            if s and s.year == league.year:
                games = s.standings(league.places).records[team]
                score += 3 * (games.percent - 0.5) * self.office.played
            if team != league.mine:
                score += (league.gms[team].personality.win_now - 50) / 60
            self._plans[team] = (TeamStrategy.CONTEND if score > 0.6 else TeamStrategy.REBUILD if score < -0.7
                                 else TeamStrategy.RETOOL)
        return self._plans[team]

    def _role(self, team: str, player: Player, men: list[Player]) -> float:
        """A third quarterback is worth little to a team with a good first one."""
        group = group_of(player)
        mine = self.rating(team, player)
        ahead = sum(self.rating(team, p) > mine for p in men if p.id != player.id and group_of(p) == group)
        if ahead < STARTERS[group]:
            return 1.0
        if player.age <= 24 and group not in ("K", "P"):
            return 0.55
        return (0.2 if group in ("QB", "K", "P") else 0.5) if ahead == STARTERS[group] else 0.25

    def value(self, team: str, player: Player, men: list[Player], contract: Contract | None = None) -> float:
        """What having him under this contract is worth: good years at a fair price, minus some of the price."""
        office, y = self.office, self.office.year
        contract = contract or office.league.contracts[player.id]
        rating, role = self.rating(team, player), self._role(team, player, men)
        total, safe = 0.0, 0.0
        for i, (_, c) in enumerate(contract.ahead(y)[:5]):
            share = 1 - office.played if i == 0 else 1.0
            grown = rating + min(i, max(0, 26 - player.age))
            worth = (self.market.value(player, grown, player.age + i) - RULES.minimum) * role
            total += HORIZON[self.strategy(team)][i] * share * (worth - 0.6 * (c.salary - RULES.minimum))
            safe += c.guaranteed * share
        # Whoever has him when the deal ends can keep him, at a fair price. That is worth something too.
        for i in range(len(contract.ahead(y)), 4):
            grown = rating + min(i, max(0, 26 - player.age))
            total += 0.4 * HORIZON[self.strategy(team)][i] * role * (self.market.value(player, grown, player.age + i) - RULES.minimum)
        return max(total, -safe)        # he could always be cut

    def lineup(self, team: str, men: list[Player]) -> float:
        """This year's starters."""
        total = 0.0
        for group, count in STARTERS.items():
            best = sorted(((self.rating(team, p), p) for p in men if group_of(p) == group), key=lambda x: -x[0])[:count]
            total += sum(self.market.value(p, r) for r, p in best)
            if len(best) < count:
                stand_in = next(p for t in self.office.league.teams.values() for p in t.players if group_of(p) == group)
                total += (count - len(best)) * self.market.value(stand_in, EMPTY, 25)
        return total

    def judge(self, team: str, other: str, out: list[Player], back: list[Player]) -> Answer:
        """Would this team send `out` to `other` for `back`?"""
        league, office = self.office.league, self.office
        men = league.teams[team].players
        gone = {p.id for p in out}
        after = [p for p in men if p.id not in gone] + back
        lost = sum(max(0.0, self.value(team, p, men)) if len(out) > 1 else self.value(team, p, men) for p in out)
        # Four spare parts are not a star: each extra man counts for less.
        gained = 0.0
        for i, v in enumerate(sorted((self.value(team, p, after) for p in back), reverse=True)):
            gained += v * max(0.25, 1 - 0.25 * i) if v > 0 else v
        now = HORIZON[self.strategy(team)][0] * (1 - office.played)
        gained += 0.5 * now * (self.lineup(team, after) - self.lineup(team, men))
        price = 1.0 + 0.06 * max(0.0, lost)
        # Whoever gives up the best man in a trade wants to be paid for it.
        top = lambda group: max(((self.market.value(p, self.rating(team, p)), p) for p in group), key=lambda x: x[0])
        (best_out, star), (best_back, _) = top(out), top(back)
        if best_out > best_back:
            price += 0.6 * (best_out - best_back) * self._role(team, star, men)
        if other == league.mine:        # word gets around about somebody who deals all the time
            done = sum(m[0] == league.year and " trade " in m[2] and league.mine in m[3] for m in league.news)
            price += 0.06 * max(0, done - 1) * max(3.0, lost)
        if team != league.mine:
            who = league.gms[team].personality
            price += (60 - who.trade_appetite) * 0.03 + max(0, who.loyalty - 50) * 0.02
            if league.places[team] == league.places[other]:
                price += 1 + 0.1 * max(0.0, lost)       # nobody likes to help a rival
        gap = lost + max(0.3, price) - gained
        if office.after_trade(team, out, back) < 0 and team != league.mine:
            return Answer(False, max(gap, 0.0), "They do not have the cap space for it.")
        if gap <= 0:
            return Answer(True, gap, "They accept.")
        size = max(lost, gained, 5.0)
        if gained <= 0.5:
            why = "They have no use for what you are offering."
        elif gap < 0.12 * size + 1:
            why = "They are close. A little more would do it."
        elif gap < 0.4 * size:
            why = "They are listening, but they want clearly more."
        else:
            why = "They are not interested at that price."
        return Answer(False, gap, why)


class AIFrontOffice:
    """Runs every team that is not yours."""

    def __init__(self, office: Office):
        self.office = office
        self.valuer = AssetValuer(office)

    @property
    def league(self) -> League:
        return self.office.league

    def others(self) -> list[str]:
        return [t for t in self.league.teams if t != self.league.mine]

    # --- staying legal ----------------------------------------------------

    def settle(self, team: str) -> list[str]:
        """Down to the limit, up to a full roster and under the cap. Returns whom a team signed."""
        office, league, signed = self.office, self.league, []
        for _ in range(150):
            men = league.teams[team].players
            have = {g: sum(group_of(p) == g for p in men) for g in KEEP}
            short = [g for g in KEEP if have[g] < KEEP[g]]
            if team != league.mine and office.space(team) < 0:
                if not self.save_money(team):
                    raise RuntimeError(f"the {team} cannot get under the cap")
            elif len(men) > RULES.roster or (short and len(men) == RULES.roster):
                if team == league.mine:
                    raise NotAllowed("Your roster is full but short at " + ", ".join(short) + ". Release somebody first."
                                     if short else "You have too many players. Release somebody first.")
                spare = [p for p in men if have[group_of(p)] > KEEP[group_of(p)]]
                office.cut(team, min(spare, key=lambda p: self._missed(team, p)))
            elif len(men) < RULES.roster:
                groups = short or [g for g in KEEP if have[g] < CARRIED[g]] or [g for g in KEEP if g not in ("QB", "K", "P")]
                room = office.space(team)
                rich = room > 1.6 * (RULES.roster - len(men))
                able = [(p, pay) for p in league.free_agents if group_of(p) in groups
                        if (pay := min(1.5 if rich else RULES.minimum, max(RULES.minimum, 0.5 * office.market.value(p)))) * (1 - office.played) <= room]
                able = [(p, pay) for p, pay in able if not office.just_cut(team, p)]
                if team == league.mine:     # you pay what his agent asks
                    able = [(p, pay) for p, _ in able if (pay := Agent(office, p).asks(team, 1)) <= CHEAP
                            and pay * (1 - office.played) <= room]
                if not able and room >= RULES.minimum and (team == league.mine or all(group_of(p) not in groups or office.just_cut(team, p) for p in league.free_agents)):
                    league.walk_on(groups[0])       # nobody left who plays there
                    continue
                if not able:
                    if team == league.mine or not self.save_money(team):
                        raise NotAllowed("There is no cap space left to fill the roster.")
                    continue
                p, pay = max(able, key=lambda x: self.valuer.rating(team, x[0]) - 2 * (have[group_of(x[0])] - CARRIED[group_of(x[0])]))
                office.sign(team, p, make_contract(office.year, 1, pay, 0.0, office.played))
                signed.append(p.name)
            else:
                return signed
        raise RuntimeError(f"the {team} cannot put a roster together: {len(men)} men, short at {short}, {office.space(team):.1f} left")

    def _missed(self, team: str, p: Player) -> float:
        """What a team loses by letting him go, with the money it gets back taken off."""
        men = self.league.teams[team].players
        return ((self.office.market.value(p, self.valuer.rating(team, p)) - RULES.minimum) * self.valuer._role(team, p, men)
                - 0.8 * self.office.cut_effect(p).saved)

    def save_money(self, team: str) -> bool:
        """One step: cut somebody who is not worth it, or push a big salary into later years."""
        office, league = self.office, self.league
        men = league.teams[team].players
        have = {g: sum(group_of(p) == g for p in men) for g in KEEP}
        cuts = [p for p in men if office.cut_effect(p).saved > RULES.minimum + 0.2 and have[group_of(p)] > STARTERS[group_of(p)]]
        cuts.sort(key=lambda p: self._missed(team, p) / office.cut_effect(p).saved)
        if cuts and self._missed(team, cuts[0]) < 0:
            office.cut(team, cuts[0])
            return True
        deals = [(league.contracts[p.id].can_restructure(office.year, office.played), p.id, p) for p in men]
        most, _, p = max(deals)
        if most > 1:
            office.restructure(team, p)
            return True
        if cuts:
            office.cut(team, cuts[0])
            return True
        return False

    def pick_up(self) -> None:
        """Good players do not stay without a team for long: whoever would start somewhere better than now
        gets signed. The weakest teams go first."""
        office, league = self.office, self.league
        for team in sorted(self.others(), key=lambda t: sum(league.strength(league.teams[t]))):
            men, best = league.teams[team].players, None
            for p in league.free_agents:
                group, pay = group_of(p), office.market.value(p) * 0.75
                if group in ("K", "P") or overall(p) < 68 or office.just_cut(team, p) or pay * (1 - office.played) > office.space(team):
                    continue
                ratings = sorted((self.valuer.rating(team, q) for q in men if group_of(q) == group), reverse=True)
                gain = self.valuer.rating(team, p) - ratings[STARTERS[group] - 1]
                if gain > 1.5 and (best is None or gain > best[0]):
                    best = gain, p, pay
            if best:
                office.sign(team, best[1], make_contract(office.year, 1, best[2], 0.2, office.played))
                self.settle(team)

    # --- trades -----------------------------------------------------------

    def _find_return(self, seller: str, buyer: str, wanted: Player) -> list[Player] | None:
        """The least a buyer can give that the seller takes, if the buyer still wants it then."""
        men = [p for p in self.league.teams[buyer].players if group_of(p) not in ("K", "P")]
        price = self.valuer.value(seller, wanted, self.league.teams[seller].players)
        rough = {p.id: self.valuer.value(buyer, p, self.league.teams[buyer].players) for p in men}
        ranked = sorted(men, key=lambda p: rough[p.id])
        likely = [p for p in ranked if abs(rough[p.id] - price) < 0.6 * abs(price) + 6][:25]
        small = [p for p in ranked if 0.5 < rough[p.id] < 0.5 * abs(price) + 3][-4:]
        for back in [[p] for p in likely] + [[p, q] for p in likely[-10:] for q in small if p is not q]:
            if self.valuer.judge(seller, buyer, [wanted], back).yes and self.valuer.judge(buyer, seller, back, [wanted]).yes:
                return back
        return None

    def _wishes(self, team: str, sellers: list[str], rng: random.Random, count: int) -> list[tuple[str, Player]]:
        """Men who would start here and are clearly better than who does."""
        out = []
        mine = self.league.teams[team].players
        for group in STARTERS:
            if group in ("K", "P"):
                continue
            ratings = sorted((self.valuer.rating(team, p) for p in mine if group_of(p) == group), reverse=True)
            bar = ratings[STARTERS[group] - 1] if len(ratings) >= STARTERS[group] else EMPTY
            for other in sellers:
                out += [(other, p) for p in self.league.teams[other].players
                        if group_of(p) == group and self.valuer.rating(team, p) > bar + 4]
        rng.shuffle(out)
        return out[:count]

    def trade_week(self, rng: random.Random) -> None:
        """Computer teams deal among themselves. Now and then one comes to you."""
        league, office = self.league, self.office
        league.inbox = []
        if not office.trades_open:
            return
        teams = self.others()
        for buyer in rng.sample(teams, 3):
            if rng.random() > 0.2 + league.gms[buyer].personality.trade_appetite / 200:
                continue
            for seller, wanted in self._wishes(buyer, [t for t in rng.sample(teams, 8) if t != buyer], rng, 6):
                if back := self._find_return(seller, buyer, wanted):
                    office.trade(buyer, back, seller, [wanted])
                    self.settle(buyer)
                    self.settle(seller)
                    self.valuer = AssetValuer(office)
                    break
        if league.mine:
            for buyer in rng.sample(teams, 4):
                for _, wanted in self._wishes(buyer, [league.mine], rng, 4):
                    back = self._find_return(league.mine, buyer, wanted)
                    if back and office.after_trade(league.mine, [wanted], back) >= 0:
                        league.inbox.append({"team": buyer, "gives": [p.id for p in back], "wants": [wanted.id]})
                        break
                if len(league.inbox) == 2:
                    break

    def shop(self, players: list[Player], count: int = 5) -> list[tuple[str, list[Player]]]:
        """The best single man each team would give for these, best for you first."""
        league, mine = self.league, self.league.mine
        men, found = league.teams[mine].players, []
        gone = {p.id for p in players}
        after = [p for p in men if p.id not in gone]
        for team in self.others():
            theirs = [p for p in league.teams[team].players if group_of(p) not in ("K", "P")]
            theirs.sort(key=lambda p: -self.valuer.value(mine, p, [*after, p]))
            for p in theirs[:30]:
                if self.valuer.judge(team, mine, [p], players).yes and self.office.after_trade(mine, players, [p]) >= 0:
                    found.append((self.valuer.value(mine, p, [*after, p]), team, [p]))
                    break
        return [(team, back) for _, team, back in sorted(found, key=lambda x: -x[0])[:count]]
