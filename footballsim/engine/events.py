"""The only thing that leaves a play (design rule 3)."""
from __future__ import annotations

from dataclasses import dataclass, field

from .geometry import FIELD_WIDTH, GOAL_LINE


@dataclass(frozen=True)
class Event:
    time: float
    kind: str
    data: dict


@dataclass(frozen=True)
class Frame:
    time: float
    players: dict[str, tuple[float, float]]
    ball: tuple[float, float, float]


@dataclass(frozen=True)
class Foul:
    kind: str
    player_id: str
    spot: tuple[float, float]
    time: float
    called: bool


@dataclass(frozen=True)
class PressureCredit:
    rusher_id: str
    at_fault: tuple[str, ...]   # beaten blocker, the pair who missed an exchange, or the QB
    time: float


@dataclass(frozen=True)
class PossessionChange:
    time: float
    player_id: str
    x: float            # where he got it, in the first offense's direction
    how: str            # interception, fumble, kick or kick_caught


@dataclass
class EventLog:
    sides: dict[str, str] = field(default_factory=dict)     # player id -> offense or defense
    pressure_credit: list[PressureCredit] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    frames: list[Frame] = field(default_factory=list)
    fouls: list[Foul] = field(default_factory=list)
    possession_changes: list[PossessionChange] = field(default_factory=list)
    weapon_events: dict[str, str] = field(default_factory=dict)     # who used one, and which
    turned: bool = False        # the ball is going the other way right now
    end_reason: str | None = None
    end_time: float = 0.0

    def add(self, time: float, kind: str, **data) -> None:
        """Spots are always kept in the direction of the team that snapped the ball."""
        if self.turned and "x" in data:
            data["x"] = GOAL_LINE - data["x"]
        if self.turned and "y" in data:
            data["y"] = FIELD_WIDTH - data["y"]
        self.events.append(Event(round(time, 3), kind, data))

    def first(self, kind: str) -> Event | None:
        return next((e for e in self.events if e.kind == kind), None)
