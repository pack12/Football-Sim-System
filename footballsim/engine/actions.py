"""What a brain can ask for (diagram 4). Actions are requests; the simulator applies them."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .geometry import Vec2


class Release(Enum):
    OUTSIDE = "outside"
    INSIDE = "inside"
    HESITATE = "hesitate"


class PressTechnique(Enum):
    JAM = "jam"
    MIRROR = "mirror"
    BAIL = "bail"


class Arc(Enum):
    BULLET = "bullet"
    TOUCH = "touch"
    LOB = "lob"


class CatchStyle(Enum):
    HANDS = "hands"
    BODY = "body"
    HIGH_POINT = "high_point"
    DIVE = "dive"


class RushMove(Enum):
    SPEED = "speed"
    BULL = "bull"
    INSIDE = "inside"
    SPIN = "spin"
    SWIM = "swim"


class Evade(Enum):
    JUKE = "juke"
    POWER = "power"


class SetDepth(Enum):
    DEEP = "deep"
    BALANCED = "balanced"
    SHORT = "short"


@dataclass(frozen=True)
class MoveAction:
    target_point: Vec2
    speed: float = 1.0          # fraction of top speed
    face: Vec2 | None = None    # direction to face; None faces the way he runs


@dataclass(frozen=True)
class ReleaseAction:
    move: Release


@dataclass(frozen=True)
class PressAction:
    technique: PressTechnique
    guess: Release | None = None    # only used by MIRROR


@dataclass(frozen=True)
class ThrowAction:
    target_point: Vec2
    receiver_id: str
    velocity: float     # horizontal, yards per second
    arc: Arc


@dataclass(frozen=True)
class ThrowAwayAction:
    pass


@dataclass(frozen=True)
class CatchAction:
    style: CatchStyle


@dataclass(frozen=True)
class RushMoveAction:
    """His opening move, or a counter once he is engaged."""
    move: RushMove


@dataclass(frozen=True)
class PassSetAction:
    """How deep to set, and the next move he is sitting on."""
    depth: SetDepth
    expects: RushMove


@dataclass(frozen=True)
class ClimbAction:
    """Leave a double team for another defender."""
    next_defender: str


@dataclass(frozen=True)
class StayInAction:
    """A back gives up his route to block a blitz."""
    rusher_id: str


@dataclass(frozen=True)
class HandoffAction:
    to_player: str


@dataclass(frozen=True)
class FakeHandoffAction:
    to_player: str


@dataclass(frozen=True)
class ScrambleAction:
    """The quarterback gives up on the pass and runs. There is no going back."""


class KickKind(Enum):
    PUNT = "punt"
    FIELD_GOAL = "field_goal"
    KICKOFF = "kickoff"
    ONSIDE = "onside"


@dataclass(frozen=True)
class KickAction:
    kind: KickKind
    target: Vec2


@dataclass(frozen=True)
class FairCatchAction:
    """He gives up the return, and nobody may touch him."""


@dataclass(frozen=True)
class TackleAction:
    carrier_id: str
    controlled: bool    # breaks down first: misses less, gives up ground


@dataclass(frozen=True)
class EvadeAction:
    kind: Evade


Action = StayInAction | KickAction | FairCatchAction | HandoffAction | FakeHandoffAction | ScrambleAction | TackleAction | EvadeAction | RushMoveAction | PassSetAction | ClimbAction | MoveAction | ReleaseAction | PressAction | ThrowAction | ThrowAwayAction | CatchAction
