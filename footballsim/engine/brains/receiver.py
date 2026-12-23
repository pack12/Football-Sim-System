"""Running routes and catching."""
from __future__ import annotations

from ..actions import Action, MoveAction, Release, ReleaseAction
from ..assignments import Route
from ..geometry import Vec2
from ..players import ReceiverTendencies
from ..schedule import route_move
from ..state import Cue, CueKind
from ..view import PlayerView
from .base import Brain
from .line import cut_off, most_dangerous


class ReceiverBrain(Brain):
    """Runs his route, then plays the ball."""
    assignment: Route
    tendencies: ReceiverTendencies

    def __init__(self, *args):
        super().__init__(*args)
        self.release: Release | None = None
        self.side = 0.0

    def notice_delay(self, cue: Cue, fooled: bool) -> float:
        if cue.kind is CueKind.SNAP:    # he knows the count
            return max(0.0, self.rng.gauss(0.10, 0.03))
        return max(0.05, self.rng.gauss(0.28 - 0.0015 * self.ratings.awareness, 0.03))

    def decide(self, view: PlayerView) -> Action:
        me, route = view.me, self.assignment
        snap = view.noticed(CueKind.SNAP)
        if snap is None:
            if self.release is None and self._pressed(view):
                return self._choose_release()
            return MoveAction(me.position, 0.0)
        if view.running:
            man = most_dangerous(view)
            return MoveAction(cut_off(view, man)) if man else MoveAction(me.position + Vec2(4, 0), 0.6)
        if view.ball_estimate and self._is_mine(view):
            return self._play_ball(view)
        if self.release and me.position.x < view.line + 1.8:
            if self.release is Release.HESITATE and view.time < snap.noticed_at + 0.25:
                return MoveAction(me.position + Vec2(1, 0), 0.2)
            stem = route.points[0].position.y
            return MoveAction(Vec2(view.line + 2.2, stem + self.side * 0.8))
        return route_move(route, me.route_index, me.position, self.ratings)

    def _is_mine(self, view: PlayerView) -> bool:
        """He is the receiver whose path meets the ball."""
        spot, eta = view.ball_estimate
        mine = (view.me.position + view.me.velocity * eta - spot).length
        return not any(a.side.value == "offense" and a.id != view.passer_id and not a.blocked
                       and (a.position + a.velocity * eta - spot).length < mine
                       for a in view.visible_agents)

    def _pressed(self, view: PlayerView) -> bool:
        return any(a.position.x - view.me.position.x < 3.0 and a.side.value == "defense"
                   and abs(a.position.y - view.me.position.y) < 2 for a in view.visible_agents)

    def _choose_release(self) -> Action:
        habit = getattr(self.tendencies, "release_habit", None)
        if habit and self.rng.random() < 0.6:
            self.release = Release(habit)
        else:
            self.release = self.rng.choice(list(Release))
        inside = self.assignment.inside
        self.side = {Release.INSIDE: inside, Release.OUTSIDE: -inside}.get(
            self.release, self.rng.choice((1.0, -1.0)))
        return ReleaseAction(self.release)
