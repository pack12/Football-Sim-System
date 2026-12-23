"""A season: results, standings, statistics and the playoffs (diagrams 17 and 24)."""
from __future__ import annotations

import random
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field

from .schedule import WEEKS, Fixture, make_schedule

ROUNDS = ("Wild Card", "Divisional", "Conference Championship", "League Championship")
SEEDS = 7       # in each conference; the first one gets a week off
Place = tuple[str, str]


@dataclass(frozen=True)
class GameResult:
    """What is kept of a game. The seed is enough to play it again exactly."""
    week: int
    home: str
    away: str
    home_score: int
    away_score: int
    overtime: bool
    seed: int
    round: str = ""
    stats: dict[int, dict[str, float]] = field(default_factory=dict)     # player id -> totals
    book: dict | None = None        # only on its way from the simulator; the league keeps it, see history.py

    @property
    def winner(self) -> str | None:
        return None if self.home_score == self.away_score else self.home if self.home_score > self.away_score else self.away

    def score_of(self, team: str) -> tuple[int, int]:
        """(theirs, the other team's)"""
        mine, other = self.home_score, self.away_score
        return (mine, other) if team == self.home else (other, mine)


@dataclass
class Record:
    team: str
    wins: int = 0
    losses: int = 0
    ties: int = 0
    scored: int = 0
    allowed: int = 0
    games: list[tuple[str, float]] = field(default_factory=list)     # (opponent, 1 win, 0.5 tie, 0 loss), in order

    @property
    def percent(self) -> float:
        return share(self.games)

    def text(self) -> str:
        return f"{self.wins}-{self.losses}" + (f"-{self.ties}" if self.ties else "")

    def against(self, teams) -> list[tuple[str, float]]:
        return [g for g in self.games if g[0] in teams]

    @property
    def streak(self) -> str:
        if not self.games:
            return ""
        last, n = self.games[-1][1], 0
        for _, r in reversed(self.games):
            if r != last:
                break
            n += 1
        return f"{'W' if last == 1 else 'L' if last == 0 else 'T'}{n}"


def share(games: list[tuple[str, float]]) -> float:
    return sum(r for _, r in games) / len(games) if games else 0.5


class Standings:
    """Win percentage first, then the NFL's tiebreakers in its order, down to point difference."""

    def __init__(self, places: dict[str, Place], results: list[GameResult], coin: int = 0):
        self.places = places
        self.records = {t: Record(t) for t in places}
        for r in results:
            if r.round:
                continue
            for team, other in ((r.home, r.away), (r.away, r.home)):
                mine, theirs = r.score_of(team)
                rec = self.records[team]
                rec.scored += mine
                rec.allowed += theirs
                won = 1.0 if mine > theirs else 0.5 if mine == theirs else 0.0
                rec.games.append((other, won))
                rec.wins += won == 1
                rec.ties += won == 0.5
                rec.losses += won == 0
        flip = random.Random(f"coin-{coin}")
        self.luck = {t: flip.random() for t in sorted(places)}

    # --- tiebreakers ------------------------------------------------------

    def _division_steps(self, group: list[str]) -> list[Callable[[str], float]]:
        place = self.places[group[0]]
        division = {t for t, p in self.places.items() if p == place}
        return [lambda t: share(self.records[t].against(set(group) - {t})),
                lambda t: share(self.records[t].against(division)), self._common(group, 1), self._conference,
                self._strength_of_victory, self._strength_of_schedule, self._difference, self.luck.get]

    def _wild_card_steps(self, group: list[str]) -> list[Callable[[str], float]]:
        steps = [self._conference, self._common(group, 4), self._strength_of_victory, self._strength_of_schedule,
                 self._difference, self.luck.get]
        # Head to head only counts when it settles something: two teams that met, or a sweep.
        met = {t: self.records[t].against(set(group) - {t}) for t in group}
        if len(group) == 2:
            return [lambda t: share(met[t]), *steps]
        swept = {t: len({o for o, _ in met[t]}) == len(group) - 1 and share(met[t]) in (0.0, 1.0) for t in group}
        return [lambda t: share(met[t]) if swept[t] else 0.5, *steps]

    def _common(self, group: list[str], least: int) -> Callable[[str], float]:
        shared = set.intersection(*({o for o, _ in self.records[t].games} for t in group))
        enough = all(len(self.records[t].against(shared)) >= least for t in group)
        return lambda t: share(self.records[t].against(shared)) if enough else 0.5

    def _conference(self, t: str) -> float:
        return share(self.records[t].against({o for o, p in self.places.items() if p[0] == self.places[t][0]}))

    def _strength_of_victory(self, t: str) -> float:
        beaten = [o for o, r in self.records[t].games if r == 1]
        return sum(self.records[o].percent for o in beaten) / len(beaten) if beaten else 0.0

    def _strength_of_schedule(self, t: str) -> float:
        met = [o for o, _ in self.records[t].games]
        return sum(self.records[o].percent for o in met) / len(met) if met else 0.0

    def _difference(self, t: str) -> float:
        return self.records[t].scored - self.records[t].allowed

    def _first(self, group: list[str], steps_for: Callable) -> str:
        """Drop teams at the first step that separates them, then start over with who is left."""
        while len(group) > 1:
            for step in steps_for(group):
                best = max(step(t) for t in group)
                left = [t for t in group if step(t) > best - 1e-9]
                if len(left) < len(group):
                    group = left
                    break
            else:
                return group[0]
        return group[0]

    def _order(self, teams: list[str], steps_for: Callable, narrow: Callable = lambda g: g) -> list[str]:
        left, out = list(teams), []
        while left:
            best = max(self.records[t].percent for t in left)
            out.append(self._first(narrow([t for t in left if self.records[t].percent > best - 1e-9]), steps_for))
            left.remove(out[-1])
        return out

    # --- tables -----------------------------------------------------------

    def division(self, place: Place) -> list[str]:
        return self._order([t for t, p in self.places.items() if p == place], self._division_steps)

    def divisions(self) -> dict[Place, list[str]]:
        return {place: self.division(place) for place in dict.fromkeys(self.places.values())}

    def _best_of_each_division(self, group: list[str]) -> list[str]:
        """Two teams from one division are first sorted out between themselves."""
        by: dict[Place, list[str]] = defaultdict(list)
        for t in group:
            by[self.places[t]].append(t)
        return [self._first(g, self._division_steps) for g in by.values()]

    def seeds(self, conference: str) -> list[str]:
        """The whole conference in playoff order: division winners, then everybody else."""
        tables = [teams for place, teams in self.divisions().items() if place[0] == conference]
        winners = self._order([t[0] for t in tables], self._wild_card_steps)
        rest = self._order([t for table in tables for t in table[1:]], self._wild_card_steps, self._best_of_each_division)
        return winners + rest


@dataclass
class Season:
    year: int
    schedule: list[Fixture]
    results: list[GameResult] = field(default_factory=list)
    unseen: int | None = None       # the week of a game of yours that you have not been told about

    @property
    def week(self) -> int:
        """The next one to play."""
        done = {(r.week, r.home) for r in self.results}
        return next((f.week for f in self.schedule if (f.week, f.home) not in done), self.last_week + 1)

    @property
    def last_week(self) -> int:
        return max(f.week for f in self.schedule)

    @property
    def over(self) -> bool:
        return bool(self.champion)

    @property
    def champion(self) -> str | None:
        return next((r.winner for r in self.results if r.round == ROUNDS[-1]), None)

    def fixtures(self, week: int) -> list[Fixture]:
        return [f for f in self.schedule if f.week == week]

    def standings(self, places: dict[str, Place], without: GameResult | None = None) -> Standings:
        return Standings(places, [r for r in self.results if r is not without], self.year)

    def add(self, results: list[GameResult], places: dict[str, Place]) -> None:
        """Record a week, and draw up the next round once one is finished."""
        self.results += results
        if self.over or self.week <= self.last_week or self.last_week < WEEKS:
            return
        self.schedule += self._next_round(places)

    def _next_round(self, places: dict[str, Place]) -> list[Fixture]:
        table = self.standings(places)
        conferences = list(dict.fromkeys(c for c, _ in places.values()))
        seeds = {c: table.seeds(c)[:SEEDS] for c in conferences}
        n = self.last_week - WEEKS
        week, name = self.last_week + 1, ROUNDS[n]
        if n == 0:
            return [Fixture(week, s[i], s[SEEDS - i], name) for s in seeds.values() for i in (1, 2, 3)]
        alive = {r.winner for r in self.results if r.week == self.last_week}
        if name == ROUNDS[-1]:
            # The better record is listed as the home team. The game itself is on neutral ground.
            one, two = [next(t for t in s if t in alive) for s in seeds.values()]
            better = table.records[one].percent >= table.records[two].percent
            return [Fixture(week, one if better else two, two if better else one, name)]
        out = []
        for s in seeds.values():
            left = [t for t in s if t in alive or (n == 1 and t == s[0])]       # in seed order
            out += [Fixture(week, left[i], left[-1 - i], name) for i in range(len(left) // 2)]
        return out

    def totals(self, without: GameResult | None = None, playoffs: bool = False) -> dict[int, Counter]:
        """Season statistics by player. The playoffs are counted apart, as everywhere."""
        out: dict[int, Counter] = defaultdict(Counter)
        for r in self.results:
            if r is without or bool(r.round) != playoffs:
                continue
            for player, line in r.stats.items():
                out[player].update(line)
                out[player]["games"] += 1
        return out


def start_season(places: dict[str, Place], year: int, seed: int, order: Callable[[str], float]) -> Season:
    """`order` says who counts as having finished higher last year."""
    divisions: dict[Place, list[str]] = defaultdict(list)
    for team, place in places.items():
        divisions[place].append(team)
    for teams in divisions.values():
        teams.sort(key=order, reverse=True)
    return Season(year, make_schedule(divisions, year, random.Random(f"schedule-{seed}-{year}")))
