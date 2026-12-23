"""Who has a Weapon. Better players are likelier to, and that is the only rule: a team may end up with
several, or with none."""
from __future__ import annotations

import math
import random
from dataclasses import replace

from ..engine.players import Player
from ..engine.weapons import CATALOG
from ..game.teams import DEFENSE, OFFENSE, Team
from .talent import depth_chart, group_of, overall

HOW_COMMON = {"legendary": 1.0, "epic": 2.0, "rare": 3.0}


def arm(teams: dict[str, Team], seed: int) -> None:
    """About one for every team in the league, handed to starters."""
    rng = random.Random(f"weapons-{seed}")
    starters: dict[int, Player] = {t.roster[id].id: t.roster[id] for t in teams.values() for id in (*OFFENSE, *DEFENSE)}
    weapons = list(CATALOG.weapons.values())
    given: dict[int, str] = {}
    for _ in range(round(rng.gauss(len(teams), 2.5))):
        weapon = rng.choices(weapons, [HOW_COMMON[w.rarity] for w in weapons])[0]
        able = [p for p in starters.values() if group_of(p) in weapon.positions and p.id not in given]
        given[rng.choices(able, [math.exp((overall(p) - 75) / 5) for p in able])[0].id] = weapon.name
    for t in teams.values():
        t.players = [replace(p, weapon=given.get(p.id)) for p in t.players]
        t.roster = depth_chart(t.players)
        t.condition = {}
        t.__post_init__()
