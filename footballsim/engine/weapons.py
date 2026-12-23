"""Weapons (diagram 7). Each one bends a number somewhere in the engine. None decides a result.

The catalog is weapons.json. An effect names a hook, which is one number in one contest. Only `bend`
applies effects, so this is the one place that knows how.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING

from .assignments import ManCoverage, PassRush
from .players import Player, Position

if TYPE_CHECKING:
    from .state import PlayerAgent, PlayState


class Hook(Enum):
    # quarterback
    DOUBT = "doubt"                     # how wrong he is about who is open
    DWELL = "dwell"                     # least time on one read
    LATE_FEEL = "late_feel"             # delay before he feels a rush
    SEES_LATENESS = "sees_lateness"     # always knows a receiver was held up
    DISTANCE_MISS = "distance_miss"     # how much worse a throw gets with distance
    ARM_LIMIT = "arm_limit"
    LOB_PACE = "lob_pace"
    DEEP_TASTE = "deep_taste"
    PRESSURE = "pressure"               # what the rush does to a throw
    # running and catching
    TACKLED = "tackled"                 # chance that a tackle on him works
    RUN_THROUGH = "run_through"         # off that chance for each tackle already broken
    FREEZE_NEXT = "freeze_next"
    CONTEST = "contest"                 # chance to hold on with a defender on him
    JUMP = "jump"
    TRUST = "trust"                     # how much more open he looks to his own quarterback
    SEEN_LATE = "seen_late"             # seconds, for zone defenders
    SPEED = "speed"
    BURST = "burst"                     # acceleration
    # blocking
    BLOCK = "block"                     # leverage in a one-on-one pass block
    DRIVE = "drive"                     # who moves whom on a run block
    DOUBLE_HELP = "double_help"         # what the second blocker is worth
    # defense
    PLUG = "plug"                       # reaching a runner while still blocked
    BAT = "bat"
    BAT_REACH = "bat_reach"
    BAT_LANE = "bat_lane"
    READS_MINDS = "reads_minds"
    ADJUSTS = "adjusts"                 # used by the coach, see game/simulator.py
    UNSEEN = "unseen"
    INTERCEPT = "intercept"
    REACH = "reach"
    SMOTHER = "smother"                 # speed and agility taken from the man he covers
    BREAK_DELAY = "break_delay"
    NEVER_FOOLED = "never_fooled"
    STRIP = "strip"


@dataclass(frozen=True)
class WeaponEffect:
    hook: Hook
    op: str                 # add, mul, set, min or max
    amount: float
    condition: str | None = None

    def apply(self, value: float) -> float:
        a = self.amount
        return {"add": value + a, "mul": value * a, "set": a, "min": min(value, a), "max": max(value, a)}[self.op]


@dataclass(frozen=True)
class Weapon:
    name: str
    positions: tuple[str, ...]      # groups, as in league/talent.py
    rarity: str                     # legendary, epic or rare
    what: str
    beat: str
    effects: dict[Hook, WeaponEffect]
    uses_per_play: int | None = None
    answers: dict = field(default_factory=dict)     # how a coach plans against it


class WeaponCatalog:
    def __init__(self, path: Path = Path(__file__).with_name("weapons.json")):
        self.weapons = {}
        for w in json.loads(path.read_text(encoding="utf-8")):
            effects = {Hook(e["hook"]): WeaponEffect(Hook(e["hook"]), e["op"], e["amount"], e.get("condition"))
                       for e in w["effects"]}
            self.weapons[w["name"]] = Weapon(w["name"], tuple(w["positions"]), w["rarity"], w["what"], w["beat"],
                                             effects, w["uses_per_play"], w["answers"])

    def get(self, name: str) -> Weapon:
        return self.weapons[name]


CATALOG = WeaponCatalog()

CONDITIONS = {
    "last_two_minutes": lambda a, s: s.late,
    "passer": lambda a, s: a.id == s.passer_id and not s.returning,
    "past_20": lambda a, s: a.position.x > s.line + 20 and not s.returning,
    "blitzing": lambda a, s: isinstance(a.assignment, PassRush) and a.player.position is Position.LB,
    "past_his_man": lambda a, s: bool(a.beaten) and s.carrier_id == s.passer_id and not s.returning,
    "runner_near": lambda a, s: s.carrier_id is not None
    and abs(s.agents[s.carrier_id].position.y - a.position.y) < 1.6,
    "ball_in_air": lambda a, s: s.ball.status.value == "in_air" and s.ball.kick is None,
    "in_man": lambda a, s: isinstance(a.assignment, ManCoverage),
}


def own(player: Player, hook: Hook, value: float) -> float:
    """For a man's own decisions, where no opponent and no situation is involved."""
    if player.weapon is None:
        return value
    effect = CATALOG.get(player.weapon).effects.get(hook)
    return effect.apply(value) if effect else value


def has(player: Player, hook: Hook) -> bool:
    return player.weapon is not None and hook in CATALOG.get(player.weapon).effects


def bend(state: PlayState, agent: PlayerAgent, hook: Hook, value: float, rival: PlayerAgent | None = None) -> float:
    """The number after his Weapon. If a rival's Weapon changes the same number, they cancel."""
    if agent.player.weapon is None:
        return value
    weapon = CATALOG.get(agent.player.weapon)
    effect = weapon.effects.get(hook)
    if effect is None or (effect.condition and not CONDITIONS[effect.condition](agent, state)):
        return value
    if rival is not None and has(rival.player, hook):
        return value
    if weapon.uses_per_play is not None:
        if state.weapon_uses.get(agent.id, 0) >= weapon.uses_per_play:
            return value
        state.weapon_uses[agent.id] = state.weapon_uses.get(agent.id, 0) + 1
    note(state, agent)
    return effect.apply(value)


def note(state: PlayState, agent: PlayerAgent) -> None:
    """Goes in the log the first time a Weapon matters in a play."""
    if agent.id not in state.log.weapon_events:
        state.log.weapon_events[agent.id] = agent.player.weapon
        state.log.add(state.time, "weapon", player=agent.id, weapon=agent.player.weapon)
