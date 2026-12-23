"""Kickers, returners and the men covering and blocking for them."""
from __future__ import annotations

import math
from ..actions import (Action, CatchAction, CatchStyle, FairCatchAction, KickAction, KickKind,
                       MoveAction)
from ..assignments import CoverLane, Kick, Pursuit, ReturnWall
from ..geometry import FIELD_WIDTH, GOAL_LINE, Vec2, clamp
from ..resolvers.movement import arrival_time, top_speed
from ..state import CueKind
from ..view import PlayerView
from .base import Brain
from .defender import DefenderBrain


class KickerBrain(Brain):
    assignment: Kick

    def decide(self, view: PlayerView) -> Action:
        job = self.assignment
        if view.has_ball and view.time >= job.when:
            return KickAction(job.kind, job.target)
        return MoveAction(view.me.position, 0.0, face=Vec2(1, 0))


class CoverBrain(DefenderBrain):
    """Stays in his lane on the way down, then closes on the ball."""
    assignment: CoverLane

    def __init__(self, *args):
        super().__init__(*args)
        quick = 0.01 * (self.ratings.agility - 80)
        self.free_at = max(0.4, self.rng.gauss(2.3 - quick, 0.8)) if self.assignment.jammed else 0.0

    def decide(self, view: PlayerView) -> Action:
        me, job = view.me.position, self.assignment
        if view.noticed(CueKind.SNAP) is None or (job.wait and not view.noticed(CueKind.KICK_DOWN)):
            return MoveAction(me, 0.0)
        if view.running:
            return self._pursue(view)
        if view.time < self.free_at:
            return MoveAction(Vec2(me.x + 8, me.y), 0.35)
        if not view.ball_estimate:
            return MoveAction(Vec2(me.x + 8, job.lane))
        spot, eta = view.ball_estimate
        if view.noticed(CueKind.KICK_DOWN):
            return MoveAction(spot + Vec2(1.0 if spot.x > GOAL_LINE - 12 else 0, 0))
        # He may not touch the returner before the ball gets there.
        away = (spot - me).length
        if away < 3.0 + 2.0 * eta:
            return MoveAction(me + (spot - me).unit() * max(0.0, away - 2.2), 0.6)
        return MoveAction(Vec2(spot.x - 1.5, spot.y + (job.lane - spot.y) * clamp(away / 45, 0.05, 0.7)))


class WallBrain(Brain):
    """Gets between the coverage and the returner."""
    assignment: ReturnWall

    def decide(self, view: PlayerView) -> Action:
        me, job = view.me.position, self.assignment
        if view.noticed(CueKind.SNAP) is None or job.wait or not view.ball_estimate:
            return MoveAction(me, 0.0, face=Vec2(-1, 0))
        spot = view.ball_estimate[0]
        return MoveAction(Vec2(min(spot.x - 9, max(me.x, view.line + 3)),
                               spot.y + 0.55 * (job.lane - spot.y)), 0.9)


class ReturnerBrain(Brain):
    """Fair catch, return, or let it bounce toward the end zone. With two men deep, one calls for it."""
    BRAKE = 8.0         # yards per second squared; what it takes to be standing still under the ball

    def __init__(self, *args):
        super().__init__(*args)
        self.signaled = False
        self.nerve = self.rng.gauss(0, 0.15)
        self.leaves_it = False
        self.has_middle = self.id == "R11"

    def decide(self, view: PlayerView) -> Action:
        me = view.me
        if view.noticed(CueKind.SNAP) is None or not view.ball_estimate:
            return MoveAction(me.position, 0.0, face=Vec2(-1, 0))
        spot, eta = view.ball_estimate
        kickoff = view.ball.kick is KickKind.KICKOFF
        if view.noticed(CueKind.KICK_DOWN):
            if kickoff:
                return self._get(view, spot)
            return MoveAction(me.position + (me.position - spot).unit() * 4, 0.6)     # do not touch it
        if spot.x > (GOAL_LINE + 0.5 if kickoff else GOAL_LINE - 7):
            return MoveAction(Vec2(min(spot.x - 4, GOAL_LINE - 6), spot.y + 5), 0.5)    # let it go
        if kickoff and self._his(view, spot):
            # Out of the way, and in front of him to block.
            return MoveAction(Vec2(spot.x - 7, spot.y + (3.5 if me.position.y > spot.y else -3.5)))
        if eta < 0.7 and not self.signaled and not kickoff:
            self.signaled = True
            rush = min((arrival_time(a.position, a.velocity, spot, 9.5) for a in view.visible_agents
                        if a.side.value == "offense"), default=9.0)
            if rush - eta < 0.3 + self.nerve:
                return FairCatchAction()
        return self._get(view, spot)

    def _get(self, view: PlayerView, spot: Vec2) -> Action:
        if (spot - view.me.position).length < 1.6 and view.ball_estimate[1] < 0.4 and not view.me.catching:
            return CatchAction(CatchStyle.BODY)
        if view.noticed(CueKind.KICK_DOWN):
            return MoveAction(spot)
        # Fast on the way there, and slow enough at the end to stop under it.
        gap = (spot - view.me.position).length
        return MoveAction(spot, min(1.0, math.sqrt(2 * self.BRAKE * gap) / top_speed(self.ratings)))

    def _his(self, view: PlayerView, spot: Vec2) -> bool:
        """Is it the other deep man's ball? One of the two has the middle, so that it is never nobody's."""
        deep = [a for a in view.visible_agents if a.side.value == "defense" and a.position.x > view.line + 40]
        if not deep:
            return False
        me, him = view.me.position, max(deep, key=lambda a: a.position.x).position
        lead = (spot - him).length - (spot - me).length      # above zero: I am closer
        if view.time < 1.2:
            self.leaves_it = lead < (-3.0 if self.has_middle else 1.0)
        elif self.leaves_it and lead > 2 and (spot - him).length > 5:
            self.leaves_it = False      # the other one is not getting there
        return self.leaves_it


class PursuitBrain(DefenderBrain):
    """His side lost the ball."""
    assignment: Pursuit

    def decide(self, view: PlayerView) -> Action:
        if view.running and view.noticed(CueKind.CAUGHT):
            return self._pursue(view)
        return MoveAction(view.me.position, 0.3)
