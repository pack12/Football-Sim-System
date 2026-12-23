"""The truth during a live play (diagram 2). Brains never see any of this."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .actions import (CatchAction, Evade, KickKind, MoveAction, PassSetAction, PressAction, Release,
                      RushMove, TackleAction)
from .assignments import Assignment
from .events import EventLog, PossessionChange
from .geometry import GOAL_LINE, Vec2
from .players import Player, PlayerCondition, Ratings


class Side(Enum):
    OFFENSE = "offense"
    DEFENSE = "defense"


class CueKind(Enum):
    SNAP = "snap"
    ROUTE_BREAK = "route_break"
    BALL_THROWN = "ball_thrown"
    SCRAMBLE = "scramble"
    CAUGHT = "caught"
    HANDOFF = "handoff"
    FUMBLE = "fumble"
    KICK_DOWN = "kick_down"     # a kick has landed


class BallStatus(Enum):
    HELD = "held"
    IN_AIR = "in_air"
    LOOSE = "loose"
    DEAD = "dead"


class DisabledReason(Enum):
    OFF_BALANCE = "off_balance"


@dataclass(frozen=True)
class Cue:
    id: int
    kind: CueKind
    time: float
    source_id: str | None
    source_velocity: Vec2       # how the source was moving just before the cue
    real: bool = True


@dataclass
class PlayerAgent:
    id: str
    side: Side
    player: Player
    condition: PlayerCondition
    assignment: Assignment
    effective_ratings: Ratings
    position: Vec2
    facing: Vec2
    velocity: Vec2 = Vec2()
    noticed: dict[int, float] = field(default_factory=dict)     # cue id -> time he notices
    bit_on: set[int] = field(default_factory=set)               # fake cues he believed
    disabled_until: float = 0.0
    disabled_reason: DisabledReason | None = None
    move: MoveAction | None = None
    # receiver
    route_index: int = 0
    time_behind: float = 0.0
    release: Release | None = None
    # corner
    press: PressAction | None = None
    # blocker
    pass_set: PassSetAction | None = None
    block_target: str | None = None
    # rusher
    rush_move: RushMove | None = None
    beaten: tuple[str, ...] = ()        # whose block he got past
    # quarterback
    rush_pressure: float = 0.0          # 0 to 100
    # ball in the air
    catch: CatchAction | None = None
    catch_tried: bool = False
    fair_catch: bool = False
    shaken: int = 0             # tackles he has run through on this play
    # with the ball, or chasing it
    tackle: TackleAction | None = None
    evade: Evade | None = None
    evade_until: float = 0.0


@dataclass
class Ball:
    position: Vec2
    height: float
    velocity: Vec2 = Vec2()
    climb: float = 0.0
    status: BallStatus = BallStatus.HELD
    tipped: bool = False
    batted: tuple[str, float] | None = None     # who gets a hand up at the line, and when
    kick: KickKind | None = None    # a kick nobody has touched yet
    rolling: bool = False


@dataclass
class HandFight:
    """Press contact between a receiver and a corner."""
    receiver_id: str
    corner_id: str
    started_at: float
    foul_checked: bool = False


@dataclass
class BlockEngagement:
    """One rusher and the one or two men blocking him. Leverage 100 means he is free."""
    rusher_id: str
    blocker_ids: list[str]
    leverage: float
    started_at: float
    last_counter: float
    counter: RushMove | None = None     # tried this step, waiting to be resolved
    fit: float = 0.0                    # how well the defender took it on, for as long as it lasts
    run: bool = False                   # a run block: move him and seal him, see RunBlockModel


@dataclass
class TackleEngagement:
    """Wrapped up but not down yet. The play is dead when grip reaches 100."""
    tackler_ids: list[str]
    grip: float
    progress: float         # furthest x he has reached


@dataclass
class PlayState:
    agents: dict[str, PlayerAgent]
    ball: Ball
    line: float                 # x of the line of scrimmage
    log: EventLog
    time: float = 0.0
    carrier_id: str | None = None
    passer_id: str = ""
    cues: list[Cue] = field(default_factory=list)
    hand_fights: list[HandFight] = field(default_factory=list)
    blocks: list[BlockEngagement] = field(default_factory=list)
    tackle: TackleEngagement | None = None
    scrambling: bool = False
    loose_since: float = 0.0
    stop_at_catch: bool = False     # for drills without running after the catch
    late: bool = False              # the last two minutes of a half
    weapon_uses: dict[str, int] = field(default_factory=dict)
    returns: bool = False           # whoever takes the ball away may run with it
    returning: bool = False         # the ball has changed hands and is going the other way
    taken_by: tuple[str, str] | None = None     # (new carrier, how), until the simulator turns the play around
    exchanged: set[str] = field(default_factory=set)    # loopers whose stunt has played out

    @property
    def is_dead(self) -> bool:
        return self.log.end_reason is not None

    def opponents(self, agent: PlayerAgent) -> list[PlayerAgent]:
        return [a for a in self.agents.values() if a.side is not agent.side]

    @property
    def running(self) -> bool:
        """Someone has the ball and is no longer trying to pass."""
        return self.carrier_id is not None and (self.scrambling or self.carrier_id != self.passer_id)

    def fight_with(self, id: str) -> HandFight | None:
        return next((f for f in self.hand_fights if id in (f.receiver_id, f.corner_id)), None)

    def block_with(self, id: str) -> BlockEngagement | None:
        """The engagement a blocker or rusher is in."""
        return next((b for b in self.blocks if id == b.rusher_id or id in b.blocker_ids), None)

    def disable(self, agent: PlayerAgent, seconds: float, reason: DisabledReason) -> None:
        agent.disabled_until = max(agent.disabled_until, self.time + seconds)
        agent.disabled_reason = reason

    def take_away(self, agent: PlayerAgent, how: str) -> None:
        self.log.possession_changes.append(PossessionChange(
            round(self.time, 3), agent.id,
            GOAL_LINE - agent.position.x if self.log.turned else agent.position.x, how))

    def end(self, reason: str) -> None:
        self.ball.status = BallStatus.DEAD
        self.log.end_reason = reason
        self.log.end_time = round(self.time, 3)
