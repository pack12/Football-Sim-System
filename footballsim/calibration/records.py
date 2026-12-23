"""What a play and a drive look like, wherever they came from."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class Snap:
    """A play from scrimmage that counted, or a kick."""
    team: int                   # 0 home, 1 away
    kind: str                   # pass, sack, scramble, run, punt, field_goal, kneel, spike
    down: int
    distance: float
    ball_on: float              # yards from the offense's own goal
    quarter: int
    half_left: float
    lead: int
    yards: float = 0.0
    complete: bool = False
    intercepted: bool = False
    fumble_lost: bool = False
    air: float | None = None    # where the pass was aimed, from the line
    first_down: bool = False    # gained by the play
    touchdown: bool = False     # by the offense
    good: bool = False          # field goals


@dataclass(slots=True)
class Drive:
    team: int
    start: float
    result: str                 # touchdown, field_goal, missed, punt, turnover, downs, half, other
    red_zone: bool
    after_kickoff: bool


@dataclass(slots=True)
class GameRecord:
    score: tuple[int, int]
    snaps: list[Snap]
    drives: list[Drive]
    fouls: list[str] = field(default_factory=list)      # accepted ones, by kind
    kick_returns: list[float] = field(default_factory=list)
    punt_nets: list[float] = field(default_factory=list)
    kickoffs: int = 0
    touchbacks: int = 0
