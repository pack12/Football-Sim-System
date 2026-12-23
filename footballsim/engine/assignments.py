"""What a player was told to do (diagram 5). Assignments never change during a play."""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

from .actions import KickKind
from .geometry import BACK_LINE, FIELD_WIDTH, Vec2, clamp


@dataclass(frozen=True)
class RoutePoint:
    position: Vec2          # on the field
    speed: float = 1.0      # fraction of top speed to carry through the point
    is_fake: bool = False   # the break made at this point is a fake


@dataclass(frozen=True)
class Route:
    name: str
    points: tuple[RoutePoint, ...]
    inside: float           # +1 or -1: the y direction toward the middle of the field
    ready: float | None = None      # when to look for him; None means at his last break


@dataclass(frozen=True)
class Dropback:
    spot: Vec2
    reads: tuple[str, ...]      # receivers in order; empty means just hold the ball
    fake_to: str | None = None  # play action
    quick: bool = False         # a screen: catch, turn and throw


@dataclass(frozen=True)
class ManCoverage:
    receiver_id: str
    inside: float
    press: bool = False
    fit: RunFit | None = None


@dataclass(frozen=True)
class Block:
    """A pass set. With no target he is free to help and look for work."""
    target_id: str | None
    help_id: str | None         # whose rusher to double when nobody else shows
    protect_spot: Vec2          # a spot, not the quarterback himself
    claimed: frozenset[str] = frozenset()   # rushers somebody else already has
    fake_run: Vec2 | None = None            # a back sells the run through here first


@dataclass(frozen=True)
class Handoff:
    """The quarterback's whole job on a run."""
    to_player: str


@dataclass(frozen=True)
class RunPath:
    mesh: Vec2              # where he takes the ball
    aim: Vec2               # the hole he is supposed to look at first
    delay: float = 0.0      # a counter step before he goes


@dataclass(frozen=True)
class RunBlock:
    """Two blockers with the same target are a double team; the one with a climb target leaves."""
    target_id: str | None
    aim: Vec2                       # the hole, so he knows which side to seal
    climb_id: str | None = None
    pull_to: Vec2 | None = None     # run here behind the line first
    kick_out: bool = False          # pull straight at his man and drive him outside


@dataclass(frozen=True)
class RunFit:
    """The gap a defender owns if the play is a run, on top of his pass job."""
    gap: str                                # A, B, C or D, counting out from the center, then the side
    between: tuple[str | None, str | None]  # the linemen on its left and right; None is the open edge
    home: float                             # where the gap is before the snap

    def y_now(self, find) -> float:
        """Gaps move with the linemen who make them. `find(id)` gives a player as the caller sees
        him. A lineman who pulls leaves his gap where it was."""
        ys = []
        for id, side in zip(self.between, (-1.0, 1.0)):
            if id is None:
                continue
            man = find(id)
            if abs(man.velocity.y) < 3.0 and abs(man.position.y - self.home) < 4.0:
                ys.append(man.position.y + side * 0.9)
        return sum(ys) / len(ys) if ys else self.home


@dataclass(frozen=True)
class ZoneCoverage:
    landmark: Vec2
    half_width: float
    deep: bool                      # nobody gets behind him
    receivers: tuple[str, ...]      # everyone who might enter his zone
    fit: RunFit | None = None


@dataclass(frozen=True)
class Stunt:
    """The penetrator crashes into the looper's lane, and the looper comes around behind him."""
    penetrator_id: str
    looper_id: str
    loop_time: float = 0.45


@dataclass(frozen=True)
class PassRush:
    start: Vec2
    outside: float              # +1 or -1: the y direction away from the ball
    partner_y: float | None = None      # where the other half of the stunt lines up
    stunt: Stunt | None = None
    fit: RunFit | None = None


@dataclass(frozen=True)
class Kick:
    kind: KickKind
    target: Vec2
    when: float                 # seconds after the snap


@dataclass(frozen=True)
class CoverLane:
    """Diagram 5: run down under a kick in his lane."""
    lane: float                 # y
    wait: bool = False          # on a kickoff nobody moves until the ball comes down
    jammed: bool = False        # a gunner has to fight off the men across from him first


@dataclass(frozen=True)
class ReturnMan:
    """Fields a kick, or lets it go."""


@dataclass(frozen=True)
class ReturnWall:
    """Drops back to block for the returner."""
    lane: float
    wait: bool = False


@dataclass(frozen=True)
class Pursuit:
    """His side just lost the ball: go and get the man who has it."""


Assignment = Kick | CoverLane | ReturnMan | ReturnWall | Pursuit | Route | Dropback | ManCoverage | ZoneCoverage | Block | PassRush | Handoff | RunPath | RunBlock


@dataclass(frozen=True)
class Protection:
    """Man protection with one free helper. It sees the front, never the stunt."""
    protect_spot: Vec2
    help_on: str | None = None      # a rusher to double team

    def assign(self, line: dict[str, Vec2], rushers: dict[str, Vec2]) -> dict[str, Block]:
        """Match blockers to rushers left to right, with as little movement as possible."""
        blockers = sorted(line, key=lambda b: line[b].y)
        threats = sorted(rushers, key=lambda r: rushers[r].y)
        if len(threats) > len(blockers):
            raise ValueError("the line cannot block more rushers than it has men")

        def helpful(chosen: tuple[int, ...]) -> bool:
            if self.help_on is None:
                return True
            mine = chosen[threats.index(self.help_on)]
            return any(abs(i - mine) == 1 for i in range(len(blockers)) if i not in chosen)

        plans = [c for c in combinations(range(len(blockers)), len(threats)) if helpful(c)]
        best = min(plans, key=lambda c: sum(
            abs(line[blockers[i]].y - rushers[r].y) for i, r in zip(c, threats)))
        jobs = {blockers[i]: Block(r, None, self.protect_spot, frozenset(rushers)) for i, r in zip(best, threats)}
        for i, b in enumerate(blockers):
            if b not in jobs:
                near = min(best, key=lambda j: (
                    abs(i - j) > 1, threats[best.index(j)] != self.help_on,
                    abs(rushers[threats[best.index(j)]].y - line[b].y)))
                jobs[b] = Block(None, threats[best.index(near)], self.protect_spot,
                                frozenset(rushers))
        return jobs

# (depth, lateral, speed, is_fake). Positive lateral is toward the middle.
_SHAPES: dict[str, list[tuple]] = {
    "go": [(70, 0)],
    "slant": [(3.5, 0, 0.75), (20, 22)],
    "hitch": [(6, 0, 0.25), (4.8, 0.6, 0.0)],
    "out": [(10, 0, 0.5), (10, -10, 0.2)],
    "dig": [(12, 0, 0.5), (12.5, 32)],
    "post": [(12, 0, 0.85), (60, 22)],
    "corner": [(12, 0, 0.8), (34, -10.5, 0.6)],
    "comeback": [(15, 0, 0.25), (12.5, -3.5, 0.0)],
    "sluggo": [(3.5, 0, 0.75, True), (6, 3.5, 0.75), (70, 5)],
    "curl": [(12, 0, 0.3), (10, 1.2, 0.0)],
    "seam": [(70, 1.5)],
    "stick": [(6, 0, 0.3), (5.6, -2.5, 0.0)],
    "drag": [(2.5, 1, 0.7), (6, 30)],
    "deep_over": [(9, 0, 0.8), (20, 30)],
    "quick_out": [(1.5, -1, 0.8), (4.5, -14, 0.2)],
    "swing": [(4, -4.5, 0.8), (7, -10), (30, -12)],     # from the backfield
    "check_down": [(4.5, -2.5, 0.6), (7.5, -2.5, 0.2)],  # from the backfield
    "flat_back": [(1.4, -4, 0.9), (3.4, -9, 0.9), (6.5, -16)],      # from the backfield, caught behind the line
    "bubble": [(-1.4, -1.5, 0.8), (-1.6, -6.5, 0.9), (2, -11)],     # a slot receiver's screen
    "stalk": [(3, 0.5, 0.4), (4.5, 1, 0.0)],            # not going out for a pass, only blocking for one
    "out_and_up": [(7, 0, 0.6, True), (7.6, -2.5, 0.6), (70, -4)],
}
DEEPEST = BACK_LINE - 1.5
ROUTE_NAMES = ("go", "slant", "hitch", "out", "dig", "post", "corner", "comeback", "sluggo",
               "out_and_up")
# Routes the quarterback should look at before or without a clear break.
_READY = {"drag": 1.5, "quick_out": 1.1, "swing": 1.8, "check_down": 2.0, "flat_back": 1.0, "bubble": 0.7,
          "stalk": 9.0}


# Routes on which a back looks for a blitz before he goes, and how long he looks.
CHECKS_FIRST = ("check_down", "swing")
LOOK = 0.55


def make_route(name: str, start: Vec2, inside: float) -> Route:
    """Near the goal line there is less room, so a route is cut off at the back of the end zone
    and any later part of it runs along the back line."""
    points, before = [], start
    for depth, across, *rest in _SHAPES[name]:
        x, y = start.x + depth, start.y + inside * across
        if x > DEEPEST:
            if before.x < DEEPEST - 1:
                y = before.y + (y - before.y) * (DEEPEST - before.x) / (x - before.x)
            x = DEEPEST
        before = Vec2(x, clamp(y, 1.5, FIELD_WIDTH - 1.5))
        points.append(RoutePoint(before, *rest))
    return Route(name, tuple(points), inside, _READY.get(name))
