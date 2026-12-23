"""Teams and the units they send out."""
from __future__ import annotations

import random
from dataclasses import dataclass, field, replace

from ..engine.players import (Player, PlayerCondition, make_cb, make_kicker, make_lb, make_punter,
                              make_s)
from ..engine.playbook import FRONT_SPOTS, LINE_SPOTS, SKILL_SPOTS
from ..passplay import MAKERS
from .coach import Coach, make_coach

OFFENSE = ("QB", *SKILL_SPOTS, *LINE_SPOTS)
DEFENSE = tuple(id for id in MAKERS if id not in OFFENSE)
# Special teams regulars, who are backups the rest of the time.
COVER = {f"K{i}": make_lb if i in (3, 4, 5, 6) else make_cb if i in (9, 10) else make_s for i in range(1, 11)}
WALL = {f"R{i}": make_lb if i in (2, 3, 4, 5, 9, 10) else make_cb if i in (7, 8) else make_s for i in range(1, 11)}


# Who comes in for whom, and how often. Nobody carries the ball or rushes the passer on every snap.
RELIEF = {"RB": ("RB2", 0.36), "RE": ("RE2", 0.28), "LE": ("LE2", 0.28), "NT": ("NT2", 0.34), "DT": ("DT2", 0.34)}


@dataclass
class Team:
    name: str
    coach: Coach
    roster: dict[str, Player]           # by depth chart spot, special teams included
    condition: dict[str, PlayerCondition] = field(default_factory=dict)
    city: str = ""
    colors: tuple[str, ...] = ()        # his first choice, then the one for when they clash
    players: list[Player] = field(default_factory=list)     # everybody, not only the depth chart

    def __post_init__(self):
        self.condition = self.condition or {id: PlayerCondition(p) for id, p in self.roster.items()}

    def fresh(self) -> Team:
        """The same team, rested, for another game."""
        return replace(self, condition={})

    @property
    def full_name(self) -> str:
        return f"{self.city} {self.name}".strip()

    def kicking_unit(self, kind: str) -> dict[str, str]:
        """Play id -> depth chart spot."""
        if kind == "field_goal":
            line = ("WLB", "TE", *sorted(LINE_SPOTS, key=lambda id: LINE_SPOTS[id][1]), "RE", "LE")
            return {**{f"K{i + 1}": id for i, id in enumerate(line)}, "K10": "P", "K": "K"}
        return {**{id: id for id in COVER}, "K": "P" if kind == "punt" else "K"}

    def return_unit(self, kind: str) -> dict[str, str]:
        if kind == "field_goal":
            men = ("SS", "LE", "DT", "NT", "RE", "MLB", "WLB", "NB", "CB1", "CB2", "FS")
            return {f"R{i + 1}": id for i, id in enumerate(men)}
        unit = {id: id for id in WALL}
        unit["R11"] = "H"
        if kind == "kickoff":
            unit["R10"] = "RB"
        return unit


def vary(player: Player, name: str, rng: random.Random, better: float) -> Player:
    """Someone who plays the position, but not the average one."""
    r = player.ratings
    form = rng.gauss(better, 4.0)       # good players tend to be good at most things
    def roll(value: float, spread: float = 4.0) -> float:
        return max(20.0, min(99.0, value + form + rng.gauss(0, spread)))
    return replace(player, name=name, ratings=replace(
        r, speed=max(30.0, min(99.0, r.speed + form / 2 + rng.gauss(0, 3))), strength=roll(r.strength),
        agility=roll(r.agility), awareness=roll(r.awareness), stamina=roll(r.stamina),
        skills={k: roll(v) for k, v in r.skills.items()}))


def make_team(name: str, seed: int, better: float = 0.0) -> Team:
    """`better` shifts every rating, so 0 is an average team and 5 a very good one."""
    rng = random.Random(f"{name}-{seed}")
    makers = {**MAKERS, **COVER, **WALL, "K": make_kicker, "P": make_punter}
    backup = {*COVER, *WALL}
    roster = {id: vary(make(id), id, rng, better - (6 if id in backup else 0)) for id, make in makers.items()}
    return Team(name, make_coach(f"{name} coach", rng), roster)
