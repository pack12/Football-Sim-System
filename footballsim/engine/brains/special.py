"""Kickers, returners and the men covering and blocking for them."""
from __future__ import annotations

from ..actions import (Action, CatchAction, CatchStyle, FairCatchAction, KickAction, KickKind,
                       MoveAction)
from ..assignments import CoverLane, Kick, Pursuit, ReturnWall
from ..geometry import FIELD_WIDTH, GOAL_LINE, Vec2, clamp
from ..resolvers.movement import arrival_time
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
    """Fair catch, return, or let it bounce toward the end zone."""

    def __init__(self, *args):
        super().__init__(*args)
        self.signaled = False
        self.nerve = self.rng.gauss(0, 0.15)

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
        if eta < 0.7 and not self.signaled and not kickoff:
            self.signaled = True
            rush = min((arrival_time(a.position, a.velocity, spot, 9.5) for a in view.visible_agents
                        if a.side.value == "offense"), default=9.0)
            if rush - eta < 0.55 + self.nerve:
                return FairCatchAction()
        return self._get(view, spot)

    def _get(self, view: PlayerView, spot: Vec2) -> Action:
        if (spot - view.me.position).length < 1.6 and view.ball_estimate[1] < 0.4 and not view.me.catching:
            return CatchAction(CatchStyle.BODY)
        return MoveAction(spot)


class PursuitBrain(DefenderBrain):
    """His side lost the ball."""
    assignment: Pursuit

    def decide(self, view: PlayerView) -> Action:
        if view.running and view.noticed(CueKind.CAUGHT):
            return self._pursue(view)
        return MoveAction(view.me.position, 0.3)
