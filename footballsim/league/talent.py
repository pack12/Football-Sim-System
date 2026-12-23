"""How good players are, and who starts."""
from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass, replace

from ..engine.geometry import clamp
from ..engine.players import (Player, make_cb, make_dt, make_edge, make_kicker, make_lb, make_ol, make_punter,
                              make_qb, make_rb, make_s, make_te, make_wr)
from ..game.teams import COVER, WALL

# What each kind of player lives on, and how much. The league talks about edge rushers and tackles
# where the engine only knows linemen, so groups are finer than Position.
GROUPS = {
    "QB": (make_qb, {"accuracy": 4, "awareness": 3, "arm_strength": 2, "speed": 0.5, "agility": 0.5}),
    "RB": (make_rb, {"elusiveness": 2, "break_tackle": 2, "speed": 2, "agility": 1.5, "awareness": 1.5, "catching": 1}),
    "WR": (make_wr, {"catching": 2, "speed": 2, "release": 2, "agility": 1.5, "traffic": 1.5, "awareness": 1}),
    "TE": (make_te, {"catching": 2, "run_block": 2, "traffic": 1.5, "speed": 1.5, "pass_block": 1, "awareness": 1}),
    "OL": (make_ol, {"pass_block": 3, "run_block": 3, "strength": 1.5, "awareness": 1, "agility": 1}),
    "EDGE": (make_edge, {"finesse": 2.5, "power": 2.5, "agility": 1, "strength": 1, "tackling": 1, "speed": 1}),
    "DT": (make_dt, {"power": 3, "strength": 2, "finesse": 1.5, "tackling": 1, "awareness": 1}),
    "LB": (make_lb, {"tackling": 2.5, "awareness": 2, "zone_coverage": 1.5, "speed": 1.5, "man_coverage": 1, "power": 1}),
    "CB": (make_cb, {"man_coverage": 2.5, "zone_coverage": 2, "speed": 2, "agility": 1, "awareness": 1.5, "traffic": 1}),
    "S": (make_s, {"zone_coverage": 2.5, "awareness": 2, "tackling": 2, "speed": 1.5, "man_coverage": 1}),
    "K": (make_kicker, {"kick_accuracy": 2, "leg": 1}),
    "P": (make_punter, {"leg": 2, "kick_accuracy": 1}),
}
# The 53. Starters first, so this is also how many of each are supposed to be good.
CARRIED = {"QB": 3, "RB": 4, "WR": 6, "TE": 3, "OL": 9, "EDGE": 5, "DT": 5, "LB": 6, "CB": 6, "S": 4, "K": 1, "P": 1}
STARTERS = {"QB": 1, "RB": 1, "WR": 3, "TE": 1, "OL": 5, "EDGE": 2, "DT": 2, "LB": 2, "CB": 3, "S": 2, "K": 1, "P": 1}
NUMBERS = {"QB": (1, 19), "RB": (20, 49), "WR": (10, 19), "TE": (80, 89), "OL": (60, 79), "EDGE": (90, 99),
           "DT": (90, 99), "LB": (40, 59), "CB": (20, 39), "S": (20, 49), "K": (1, 9), "P": (1, 9)}
# The jobs on the field, best man first.
SPOTS = {"QB": ("QB",), "RB": ("RB",), "WR": ("X", "Z", "H"), "TE": ("TE",), "OL": ("LT", "RT", "C", "LG", "RG"),
         "EDGE": ("RE", "LE"), "DT": ("NT", "DT"), "LB": ("MLB", "WLB"), "CB": ("CB1", "CB2", "NB"),
         "S": ("FS", "SS"), "K": ("K",), "P": ("P",)}
AVERAGE = 75.0          # an average starter, at any position


def group_of(player: Player) -> str:
    """Edge rushers and tackles share a Position. Weight tells them apart, as it does in life."""
    if player.position.value == "DL":
        return "EDGE" if player.body.weight < 285 else "DT"
    return player.position.value


def _weighted(player: Player, group: str) -> float:
    r, weights = player.ratings, GROUPS[group][1]
    value = lambda k: getattr(r, k) if hasattr(r, k) else r.skill(k)
    return sum(w * value(k) for k, w in weights.items()) / sum(weights.values())


_BASE = {g: _weighted(make(), g) for g, (make, _) in GROUPS.items()}


def overall(player: Player) -> float:
    """One number, on the same scale for everybody: 75 is an average starter, 90 a star."""
    group = group_of(player)
    return clamp(AVERAGE + _weighted(player, group) - _BASE[group], 20, 99)


def create_player(group: str, talent: float, name: str, age: int, rng: random.Random) -> Player:
    """`talent` is how far above an average starter he is. His skills scatter around that."""
    base = GROUPS[group][0]()
    r = base.ratings
    roll = lambda value, spread=4.5: clamp(value + talent + rng.gauss(0, spread), 15, 99)
    body = replace(base.body, height=base.body.height + rng.gauss(0, 0.025),
                   weight=round(base.body.weight * clamp(rng.gauss(1, 0.025), 0.95, 1.05)))
    habits = {k: round(clamp(v + rng.gauss(0, 12), 5, 95)) if isinstance(v, int) else v
              for k, v in vars(base.tendencies).items()}
    return replace(
        base, name=name, age=age, body=body, tendencies=replace(base.tendencies, **habits),
        # Speed can hardly be taught, so it follows talent less than skill does.
        ratings=replace(r, speed=clamp(r.speed + 0.5 * talent + rng.gauss(0, 3), 25, 99), strength=roll(r.strength),
                        agility=roll(r.agility), awareness=roll(r.awareness), stamina=roll(r.stamina, 6),
                        durability=roll(r.durability, 8), skills={k: roll(v) for k, v in r.skills.items()}))


def shift(player: Player, amount: float) -> Player:
    """The same player, better or worse at everything he does."""
    r = player.ratings
    move = lambda v: clamp(v + amount, 15, 99)
    return replace(player, ratings=replace(
        r, speed=clamp(r.speed + amount / 2, 25, 99), strength=move(r.strength), agility=move(r.agility),
        awareness=move(r.awareness), skills={k: move(v) for k, v in r.skills.items()}))


def depth_chart(players: list[Player]) -> dict[str, Player]:
    """The best man at each spot. Special teams are for the backups, best first."""
    ranked: dict[str, list[Player]] = {g: [] for g in GROUPS}
    for p in sorted(players, key=overall, reverse=True):
        ranked[group_of(p)].append(p)
    chart = {spot: man for group, spots in SPOTS.items() for spot, man in zip(spots, ranked[group], strict=False)}
    starting = {p.id for p in chart.values()}
    # First off the bench, where the league rotates.
    for spot, group, nth in (("RB2", "RB", 1), ("RE2", "EDGE", 2), ("LE2", "EDGE", 3), ("NT2", "DT", 2), ("DT2", "DT", 3)):
        if len(ranked[group]) > nth:
            chart[spot] = ranked[group][nth]
    bench = {g: [p for p in men if p.id not in starting] for g, men in ranked.items()}
    for unit in (COVER, WALL):      # a man can be on both units, never twice on one
        used: set[int] = set()
        for spot, make in unit.items():
            wanted = {make_lb: "LB", make_cb: "CB", make_s: "S"}[make]
            order = [*bench[wanted], *(p for g in ("S", "LB", "CB", "RB", "WR", "TE", "EDGE") for p in bench[g])]
            man = next((p for p in order if p.id not in used), None)
            if man is None:         # in the spring a roster can be half empty
                continue
            used.add(man.id)
            chart[spot] = man
    return chart


def problems(players: list[Player]) -> list[str]:
    """What stops this from being a legal roster."""
    found = [] if len(players) <= 53 else [f"{len(players)} players, and the limit is 53"]
    have = Counter(group_of(p) for p in players)
    return found + [f"needs {n} at {g} and has {have[g]}" for g, n in STARTERS.items() if have[g] < n]


@dataclass(frozen=True)
class Shape:
    """How uneven the league is. `team` was set so that teams differ as much as NFL teams do."""
    team: float = 1.55          # a whole team
    unit: float = 1.0           # its offense or its defense
    player: float = 5.0         # one starter
    star: float = 0.08          # how often somebody is special
