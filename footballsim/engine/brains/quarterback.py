"""Diagram 13: work through the reads, and change plans under pressure."""
from __future__ import annotations

import math
from dataclasses import replace

from ..actions import (Action, Arc, Evade, EvadeAction, FakeHandoffAction,
                       HandoffAction, MoveAction, ScrambleAction, ThrowAction,
                       ThrowAwayAction)
from ..assignments import Dropback, Handoff
from ..geometry import BACK_LINE, FIELD_WIDTH, Vec2, clamp
from ..resolvers.movement import top_speed
from ..resolvers.passing import GRAVITY
from ..state import Cue
from ..view import PlayerView
from ..weapons import Hook
from .base import Brain
from .carrier import free_run, nearest_defenders


MESH_RANGE = 1.15


class HandoffBrain(Brain):
    """Give it to the back. If they never meet, keep it and run."""
    assignment: Handoff

    def notice_delay(self, cue: Cue, fooled: bool) -> float:
        return 0.0

    def decide(self, view: PlayerView) -> Action:
        stay = MoveAction(view.me.position, 0.0, face=Vec2(1, 0))
        if not view.has_ball:
            return stay
        back = view.agent(self.assignment.to_player)
        if (back.position - view.me.position).length < MESH_RANGE and view.time > 0.3:
            return HandoffAction(back.id)
        return ScrambleAction() if view.time > 1.6 else stay


class QBBrain(Brain):
    assignment: Dropback
    NO_BREAK_READY = 2.1
    SET = 1.7               # his feet are not ready before this, unless he is under pressure
    QUICK = 0.65
    DEEP = 0.11             # extra yards of openness a long throw is worth to him, per yard past 15
    TUCK = 3.5              # yards past the line a run has to promise to come before any throw
    HOT = 0.8               # how open a man has to look to throw to him under pressure
    RUN = 0.0               # yards added to what a scramble looks worth
    DWELL = 0.55            # least time on one read before moving on
    PRESSURED = 50.0

    def __init__(self, *args):
        super().__init__(*args)
        self.sees_lateness: dict[str, bool] = {}
        # A shaky quarterback keeps drifting back, which gives up the edge.
        self.drift = max(0.0, 72 - self.ratings.awareness) * 0.06
        self.climbed = False
        self.faked = False
        # Selling a run takes time.
        self.set_at = self.QUICK if self.assignment.quick else self.SET + (0.5 if self.assignment.fake_to else 0.0)
        self.read = 0
        self.read_since = 0.0
        self.felt_at: float | None = None
        self.evaded: set[str] = set()
        reads = self.assignment.reads
        # A good one looks a defender off before coming back to his first read.
        self.look_off = len(reads) > 1 and self.rng.random() < 0.012 * (self.ratings.awareness - 50)

    def notice_delay(self, cue: Cue, fooled: bool) -> float:
        return 0.0

    def decide(self, view: PlayerView) -> Action:
        reads = self.assignment.reads
        if self.assignment.fake_to and not self.faked and view.has_ball:
            back = view.agent(self.assignment.fake_to)
            if (back.position - view.me.position).length < MESH_RANGE or view.time > 0.9:
                self.faked = True
                return FakeHandoffAction(back.id)
            return MoveAction(view.me.position, 0.0, face=Vec2(1, 0))
        if not view.has_ball or not reads:
            return self._pocket_move(view)
        if self._feels_pressure(view):
            return self._under_pressure(view)
        target = reads[self.read]
        waited = view.time - max(self._ready_time(view, target),
                                 self.set_at if len(reads) > 1 else 0.0)
        if waited >= 0:
            if self.read_since == 0.0:
                self.read_since = view.time
            throw, open_by = self._option(view, target)
            if throw and open_by >= self._need(view, waited):
                return throw
            if len(reads) == 1:
                if waited > 1.5:
                    return ThrowAwayAction()
            elif view.time - self.read_since >= self.bend(Hook.DWELL, self.DWELL + 0.004 * (75 - self.ratings.awareness)):
                self.read = (self.read + 1) % len(reads)
                self.read_since = 0.0
        elif len(reads) > 1 and waited < -0.4 and self.read > 0 and view.time > 1.5:
            self.read = (self.read + 1) % len(reads)    # not worth waiting for
        if len(reads) > 1 and view.time > 3.6 + 0.012 * (self.tendency("hold_ball") - 50):
            return self._bail_out(view)
        return self._look(view, self._pocket_move(view))

    # --- choosing ---------------------------------------------------------

    def _need(self, view: PlayerView, waited: float) -> float:
        """How open a receiver has to look before he lets it go."""
        need = 2.0 - 0.02 * (self.tendency("risk_tolerance") - 50) + 0.01 * (self.tendency("hold_ball") - 50)
        if len(self.assignment.reads) == 1:
            return need - 2.0 * waited
        return max(0.4, need + 0.3 - 0.9 * max(0.0, view.time - 2.3))

    def _ready_time(self, view: PlayerView, target: str) -> float:
        known = view.known_routes[target]
        if known.schedule.ready is not None:
            return known.schedule.ready
        breaks = known.schedule.break_times
        late = known.time_behind if self.sees_lateness.get(target) else 0.0
        return (breaks[-1] - 0.1 if breaks else self.NO_BREAK_READY) + late

    def _option(self, view: PlayerView, target: str) -> tuple[ThrowAction | None, float]:
        """The throw he would make to this receiver, and how open it looks."""
        known = view.known_routes[target]
        off_path = view.agent(target).position - known.schedule.at(view.time - known.time_behind)
        aware = self._sees_disruption(target, known.time_behind, off_path)
        late = known.time_behind if aware else 0.0
        if aware and self._held_up(view, target, known.schedule, late):
            return None, 0.0
        throw, flight = self._plan_throw(view, target, known.schedule, late,
                                         off_path * 0.6 if aware else Vec2())
        if throw is None:
            return None, 0.0
        looks = view.apparent_openness(target, throw.target_point, flight) + known.trust
        if len(self.assignment.reads) > 1:      # the longer it hangs, the more can go wrong
            looks -= 0.8 * max(0.0, flight - 1.0)
            if self.felt_at is None:        # but it pays more, when there is time for it
                looks += self.bend(Hook.DEEP_TASTE, self.DEEP) * max(0.0, throw.target_point.x - view.line - 15)
        return throw, looks

    # --- pressure ---------------------------------------------------------

    def _feels_pressure(self, view: PlayerView) -> bool:
        me = view.me.position
        # An unblocked man coming is the cue for the hot throw, before he is close.
        free = any(a.side.value == "defense" and not a.blocked and a.position.x < view.line + 0.5
                   and a.velocity.x < -2 and (a.position - me).length < 5.5
                   for a in view.visible_agents) and view.time > (1.5 if self.assignment.fake_to else 0.7)
        if view.me.rush_pressure < self.PRESSURED and not free:
            self.felt_at = None
            return False
        if self.felt_at is None:
            self.felt_at = view.time + self.bend(Hook.LATE_FEEL, max(0.0, 0.3 - 0.0025 * self.ratings.awareness))
        return view.time >= self.felt_at

    def _under_pressure(self, view: PlayerView) -> Action:
        """Everything is an option now: running, the hot throw, dodging, giving up the play."""
        if self._wants_to_run(view, self.TUCK):     # the lane is wide open
            return ScrambleAction()
        best, best_open = None, -99.0
        for i, target in enumerate(self.assignment.reads):
            if view.time < self._ready_time(view, target) - 0.45:
                continue
            throw, open_by = self._option(view, target)
            open_by -= 0.1 * abs(i - self.read)     # the man he is looking at is easier to find
            if throw:       # no time to step into a long one
                far = (throw.target_point - view.me.position).length
                open_by -= 0.12 * max(0.0, far - 20)
            if throw and open_by > best_open:
                best, best_open = throw, open_by
        if best and best_open >= self.HOT - 0.02 * (self.tendency("risk_tolerance") - 50):
            return best
        me = view.me.position
        close = nearest_defenders(view, 1)
        if close and close[0].id not in self.evaded and (close[0].position - me).length < 1.9:
            self.evaded.add(close[0].id)
            return EvadeAction(Evade.JUKE)
        near = close and (close[0].position - me).length < 3.2
        if near and view.time > 1.6 and self.rng.random() < 0.22 + 0.002 * (
                self.ratings.awareness - 75) - 0.002 * (self.tendency("hold_ball") - 50):
            return ThrowAwayAction()
        if self._wants_to_run(view, 3.0):
            return ScrambleAction()
        return self._pocket_move(view)

    def _bail_out(self, view: PlayerView) -> Action:
        """Nobody is open and time is up."""
        if self._wants_to_run(view, 1.0):
            return ScrambleAction()
        out = [t for t in self.assignment.reads if self._ready_time(view, t) < 50]     # not a back who stayed in
        best = max((self._option(view, t) for t in out), key=lambda o: o[1], default=(None, 0.0))
        if best[0] and best[1] > 0.0:
            return best[0]
        if view.time > 4.4:
            return ThrowAwayAction()
        return self._pocket_move(view)

    def _wants_to_run(self, view: PlayerView, enough: float) -> bool:
        if view.time < 1.3:
            return False
        urge = 0.05 * (self.tendency("scramble_urge") - 50) + 0.06 * (self.ratings.speed - 65)
        me, top = view.me.position, top_speed(self.ratings)
        others = nearest_defenders(view, 7)
        gain = max(free_run(me, math.radians(h), top, others) for h in (-60, -40, -20, 0, 20, 40, 60))
        past_line = gain - (view.line - me.x)
        return past_line + urge + self.RUN > enough

    # --- pocket -----------------------------------------------------------

    def _look(self, view: PlayerView, move: MoveAction) -> MoveAction:
        """His eyes follow his read, and zone defenders follow his eyes."""
        reads = self.assignment.reads
        if len(reads) < 2:
            return move
        target = reads[self.read]
        if self.look_off and self.read == 0 and view.time < self._ready_time(view, target) - 0.3:
            target = max(reads, key=lambda r: abs(view.agent(r).position.y
                                                  - view.agent(reads[0]).position.y))
        there = view.known_routes[target].schedule.at(view.time + 0.6)
        return replace(move, face=(there - view.me.position).unit())

    def _pocket_move(self, view: PlayerView) -> MoveAction:
        """Drop, then slide away from the rush: step up from the edge, back from the middle."""
        spot, me = self.assignment.spot, view.me.position
        rushers = [a for a in view.visible_agents if a.side.value == "defense"
                   and (a.position - me).length < 3.5]
        if view.time > 1.2 and rushers:
            inside = [a for a in rushers if abs(a.position.y - me.y) < 1.3 and a.position.x > me.x]
            if inside:
                near = min(inside, key=lambda a: (a.position - me).length)
                away = -1.0 if near.position.y > me.y else 1.0
                return MoveAction(me + Vec2(-0.6, away), 0.45, face=Vec2(1, 0))
            self.climbed = self.climbed or self.drift == 0
        if self.climbed:
            return MoveAction(spot + Vec2(1.8, 0), 0.45, face=Vec2(1, 0))
        goal = spot - Vec2(self.drift, 0)
        slow = clamp((me - goal).length / 2.5, 0.1, 0.7)
        return MoveAction(goal, slow, face=Vec2(1, 0))

    def _sees_disruption(self, target: str, late: float, off_path: Vec2) -> bool:
        """If he misses that the receiver was held up, he throws to an empty spot."""
        if target not in self.sees_lateness and (late >= 0.15 or off_path.length > 0.7):
            self.sees_lateness[target] = self.rng.random() < self.bend(Hook.SEES_LATENESS, 0.35 + 0.006 * self.ratings.awareness)
        return self.sees_lateness.get(target, False)

    def _held_up(self, view: PlayerView, target: str, schedule, late: float) -> bool:
        """Is he still fighting to get going, compared with how fast he should be moving?"""
        now = view.time - late
        planned = (schedule.at(now + 0.1) - schedule.at(now)).length / 0.1
        return view.agent(target).velocity.length < 0.6 * planned

    def _plan_throw(self, view, target, schedule, late, shift) -> tuple[ThrowAction | None, float]:
        arm = self.ratings.skill("arm_strength")
        me = view.me.position
        spot = schedule.at(view.time - late) + shift
        arc, pace, flight = Arc.BULLET, 25.0, 0.0
        for _ in range(4):      # settle on where he and the ball meet
            distance = (spot - me).length
            if distance < 20:
                arc, pace = Arc.BULLET, 21.0 + 0.05 * arm
            elif distance < 32:
                arc, pace = Arc.TOUCH, 20.0 + 0.02 * arm
            else:
                arc, pace = Arc.LOB, self.bend(Hook.LOB_PACE, 19.0)
            flight = distance / pace
            spot = schedule.at(view.time - late + flight) + shift
        loft = GRAVITY * flight / 2
        too_far = math.hypot(pace, loft) > self.bend(Hook.ARM_LIMIT, 20.0 + 0.07 * arm) and arc is Arc.LOB
        if too_far or not 0.8 < spot.y < FIELD_WIDTH - 0.8 or spot.x > BACK_LINE - 0.8:
            return None, flight
        return ThrowAction(spot, target, pace, arc), flight
