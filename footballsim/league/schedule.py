"""Who plays whom, and when. The NFL's formula: 17 games in 18 weeks.

Six games inside the division, four against another division in the conference, four against one in
the other conference, two against teams that finished in the same place, and one more of those from
the other conference.
"""
from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass

WEEKS = 18
FIRST_BYE, LAST_BYE = 5, 14
ROTATION = (((0, 1), (2, 3)), ((0, 2), (1, 3)), ((0, 3), (1, 2)))      # which divisions meet inside a conference


@dataclass(frozen=True)
class Fixture:
    week: int
    home: str
    away: str
    round: str = ""         # empty in the regular season


def pairings(divisions: dict[tuple[str, str], list[str]], year: int) -> list[tuple[str, str]]:
    """(home, away) for every game. Each division is listed in the order it finished last year."""
    conferences: dict[str, list[list[str]]] = defaultdict(list)
    for (conference, _), teams in divisions.items():
        conferences[conference].append(teams)
    one, two = conferences.values()
    games: list[tuple[str, str]] = []
    for division in (*one, *two):
        games += [(a, b) for a in division for b in division if a != b]
    for side in (one, two):
        met = ROTATION[year % 3]
        for a, b in met:
            games += four_by_four(side[a], side[b])
        # Same place, in the two divisions they do not meet in full.
        partner = {a: b for pair in met for a, b in (pair, pair[::-1])}
        # Going around the ring 0, p, q, r makes each division host one of these sets and visit once.
        ring = [0, next(j for j in range(1, 4) if partner[0] != j)]
        ring += [partner[0], partner[ring[1]]]
        for i, j in zip(ring, ring[1:] + ring[:1]):
            games += list(zip(side[i], side[j]))
    turn = year % 4
    for i in range(4):
        games += four_by_four(one[i], two[(i + turn) % 4])
        extra = list(zip(one[i], two[(i + turn + 2) % 4]))
        games += extra if year % 2 else [(b, a) for a, b in extra]
    return games


def four_by_four(a: list[str], b: list[str]) -> list[tuple[str, str]]:
    """Everyone in one division against everyone in another, two at home and two away each."""
    return [(a[i], b[j]) if (i + j) % 2 else (b[j], a[i]) for i in range(4) for j in range(4)]


def make_schedule(divisions: dict[tuple[str, str], list[str]], year: int, rng: random.Random) -> list[Fixture]:
    games = pairings(divisions, year)
    division = {t: d for d, teams in divisions.items() for t in teams}
    for _ in range(50):
        weeks = spread(games, rng)
        if weeks and improve(games, weeks, division, rng):
            order = sorted(range(len(games)), key=lambda i: (weeks[i], games[i]))
            return [Fixture(weeks[i], *games[i]) for i in order]
    raise RuntimeError("no schedule found")


def spread(games: list[tuple[str, str]], rng: random.Random) -> list[int] | None:
    """Give every game a week in which both teams are free. This is coloring the edges of a graph:
    when no week suits both, swap two weeks along a chain of games until one does."""
    at: dict[str, dict[int, int]] = defaultdict(dict)       # team -> week -> game
    weeks = [0] * len(games)
    for g in rng.sample(range(len(games)), len(games)):
        a, b = games[g]
        for _ in range(200):
            free_a = [w for w in range(1, WEEKS + 1) if w not in at[a]]
            free_b = [w for w in range(1, WEEKS + 1) if w not in at[b]]
            if both := [w for w in free_a if w in free_b]:
                weeks[g] = rng.choice(both)
                at[a][weeks[g]] = at[b][weeks[g]] = g
                break
            swap(games, weeks, at, a, rng.choice(free_a), rng.choice(free_b))
        else:
            return None
    return weeks


def swap(games, weeks, at, start: str, x: int, y: int) -> list[int]:
    """Trade weeks x and y along the chain of games through one team. Nobody ends up playing twice."""
    chain, seen, open_ = [], set(), [start]
    while open_:
        team = open_.pop()
        for w in (x, y):
            g = at[team].get(w)
            if g is not None and g not in seen:
                seen.add(g)
                chain.append(g)
                open_.append(games[g][0] if games[g][1] == team else games[g][1])
    for g in chain:
        for team in games[g]:
            at[team].pop(weeks[g], None)
    for g in chain:
        weeks[g] = y if weeks[g] == x else x
        for team in games[g]:
            at[team][weeks[g]] = g
    return chain


def improve(games, weeks: list[int], division: dict, rng: random.Random) -> bool:
    """Byes in the middle of the season, rematches well apart, and the last week inside the division."""
    at: dict[str, dict[int, int]] = defaultdict(dict)
    for g, w in enumerate(weeks):
        for team in games[g]:
            at[team][w] = g
    teams = list(at)
    rematch = {}
    for g, (a, b) in enumerate(games):
        rematch.setdefault(frozenset((a, b)), []).append(g)

    def cost(team: str) -> float:
        bye = next(w for w in range(1, WEEKS + 1) if w not in at[team])
        total = 0.0 if FIRST_BYE <= bye <= LAST_BYE else 10.0 + min(abs(bye - FIRST_BYE), abs(bye - LAST_BYE))
        last = at[team].get(WEEKS)
        total += 0.0 if last is not None and division[games[last][0]] == division[games[last][1]] else 1.5
        for other in teams:
            pair = rematch.get(frozenset((team, other)), ())
            if len(pair) == 2 and abs(weeks[pair[0]] - weeks[pair[1]]) < 4:
                total += 1.0
        return total

    costs = {t: cost(t) for t in teams}
    heat = 2.0
    for _ in range(9000):
        heat = max(0.02, heat * 0.9993)
        x, y = rng.sample(range(1, WEEKS + 1), 2)
        start = rng.choice(teams)
        chain = swap(games, weeks, at, start, x, y)
        touched = {t for g in chain for t in games[g]}
        new = {t: cost(t) for t in touched}
        change = sum(new.values()) - sum(costs[t] for t in touched)
        if change <= 0 or rng.random() < 2.718 ** (-change / heat):
            costs.update(new)
        elif chain:
            swap(games, weeks, at, start, x, y)     # put it back
    return all(c < 10 for c in costs.values())
