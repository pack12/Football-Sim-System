"""Running with the ball."""
from __future__ import annotations

import math

from ..actions import Action, Evade, EvadeAction, MoveAction
from ..assignments import RunPath
from ..geometry import FIELD_WIDTH, Vec2
from ..players import Position
from ..resolvers.movement import arrival_time, top_speed
from ..state import CueKind
from ..view import PlayerView, SeenAgent
from .base import Brain

HEADINGS = [math.radians(d) for d in range(-75, 76, 15)]
LOOK_AHEAD = (0.3, 0.6, 1.0, 1.5, 2.2)


def free_run(position: Vec2, heading: float, top: float, tacklers: list[SeenAgent],
             bodies: tuple[SeenAgent, ...] = ()) -> float:
    """Yards gained that way before someone gets there. Real bodies, no lanes invented.

    `bodies` are men tied up in blocks and his own linemen: they do not chase, but he cannot
    run through them, and a blocked defender can still stick out an arm.
    """
    way = Vec2(math.cos(heading), math.sin(heading))
    for body in bodies:
        gap = body.position - position
        ahead = gap.dot(way)
        room = 1.15 if body.side.value == "defense" else 0.75
        off = abs(gap.x * way.y - gap.y * way.x)
        if 0.2 < ahead < 5 and off < room:
            top_gain = max(0.0, ahead - 0.6) * way.x
            return min(top_gain, _open_field(position, way, top, tacklers))
    return _open_field(position, way, top, tacklers)


def _open_field(position: Vec2, way: Vec2, top: float, tacklers: list[SeenAgent]) -> float:
    gain = 0.0
    for t in LOOK_AHEAD:
        spot = position + way * (top * 0.9 * t)
        if not 0.5 < spot.y < FIELD_WIDTH - 0.5:
            break
        if any(arrival_time(d.position, d.velocity, spot, 9.5) < t for d in tacklers):
            return gain + (spot.x - position.x - gain) * 0.4
        gain = spot.x - position.x
    return gain


def nearest_defenders(view: PlayerView, count: int) -> list[SeenAgent]:
    """The unblocked ones, closest first."""
    found = [a for a in view.visible_agents if a.side.value == "defense" and not a.blocked]
    return sorted(found, key=lambda a: (a.position - view.me.position).length)[:count]


class CarrierBrain(Brain):
    def __init__(self, *args):
        super().__init__(*args)
        self.evaded: set[str] = set()
        self.heading = 0.0
        self.rethink_at = 0.0
        self.track = self.assignment.aim if isinstance(self.assignment, RunPath) else None

    def decide(self, view: PlayerView) -> Action:
        me = view.me
        close = nearest_defenders(view, 5)
        if close and close[0].id not in self.evaded and \
                (close[0].position - me.position).length < 2.3:
            self.evaded.add(close[0].id)
            r = self.ratings
            power = r.skill("break_tackle") - r.skill("elusiveness")
            return EvadeAction(Evade.POWER if self.rng.gauss(power, 15) > 0 else Evade.JUKE)
        if view.time >= self.rethink_at:
            # He commits to a path for a moment; vision decides how fast he sees a better one.
            self.rethink_at = view.time + 0.55 - 0.003 * self.ratings.awareness
            self.heading = self._best_heading(view, close)
        way = Vec2(math.cos(self.heading), math.sin(self.heading))
        return MoveAction(me.position + way * 6, self._pace(view))

    def _best_heading(self, view: PlayerView, close: list[SeenAgent]) -> float:
        me, top = view.me.position, top_speed(self.ratings)
        bodies = tuple(sorted(
            (a for a in view.visible_agents if (a.position - me).length < 6
             and (a.blocked if a.side.value == "defense" else a.role is Position.OL)),
            key=lambda a: (a.position - me).length))
        # Behind the line he presses the hole he was given before looking elsewhere.
        plan = (self.track - me).angle if self.track and me.x < self.track.x - 0.5 else None
        bounce = 0.012 * (self.tendency("bounce_outside") - 50)

        def score(h: float) -> float:
            value = free_run(me, h, top, close, bodies) + 0.8 * math.cos(h) - 0.5 * abs(h - self.heading)
            if plan is not None:
                value -= 1.6 * abs(h - plan) - bounce * abs(h)
            return value

        return max(HEADINGS, key=score)

    def _pace(self, view: PlayerView) -> float:
        """Slow to the hole, fast through it."""
        if self.track is None or view.me.position.x > view.line - 0.5:
            return 1.0
        return 0.78 - 0.003 * (self.tendency("wait_for_blocks") - 50)


class BackBrain(Brain):
    """A back on his way to take the handoff. CarrierBrain takes over once he has it."""
    assignment: RunPath

    def notice_delay(self, cue, fooled: bool) -> float:
        return max(0.0, self.rng.gauss(0.10, 0.03))

    def decide(self, view: PlayerView) -> Action:
        job = self.assignment
        if view.noticed(CueKind.SNAP) is None:
            return MoveAction(view.me.position, 0.0)
        if view.time < job.delay:       # a counter step the wrong way
            wrong = -1.0 if job.aim.y > job.mesh.y else 1.0
            return MoveAction(view.me.position + Vec2(0.3, wrong), 0.4)
        return MoveAction(job.mesh, 0.7)
