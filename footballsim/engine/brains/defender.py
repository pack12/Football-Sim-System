"""What every defender does once the ball is thrown or somebody runs with it."""
from __future__ import annotations

import math

from ..actions import Action, MoveAction, TackleAction
from ..assignments import RunFit
from ..geometry import GOAL_LINE, Vec2, clamp
from ..resolvers.movement import SPEED_TIME_CONSTANT, arrival_time, top_speed
from ..players import Position
from ..state import CueKind
from ..view import ASSUMED_TOP_SPEED, PlayerView, SeenAgent
from ..weapons import Hook
from .base import Brain


class DefenderBrain(Brain):
    TACKLE_RANGE = 1.9
    LAST_LINE = 9.0     # yards past the line where the last line of defense waits
    CUSHION = 5.0
    RALLY, WIDE = 0.0, 0.2      # how far past a catch he cannot reach a man aims
    FOOLED = 0.6        # seconds before he sees there is no ball, less for awareness
    BITE = 0.7          # scales every chance to fall for play action
    LAG = 1.2           # how far behind the ball a man flows once it is past his gap
    SHOWN = 0.35        # seconds from the line when the runner has shown his hole
    FIT_DEPTH = 2.5
    USE_FITS = True

    def __init__(self, *args):
        super().__init__(*args)
        # When he trusts what the linemen are telling him.
        self.key_time = max(0.25, self.rng.gauss(0.85 - 0.005 * self.ratings.awareness, 0.12))

    def arm(self, player, is_run: bool) -> None:
        super().arm(player, is_run)
        self.knows = is_run if self.bend(Hook.READS_MINDS, 0.0) else None
        if self.knows:
            self.key_time = 0.1

    knows: bool | None = None       # run or pass, for a Mind Reader

    def react(self, view: PlayerView) -> Action | None:
        """None means nothing has happened yet, so keep doing your job."""
        handoff = view.noticed(CueKind.HANDOFF)
        # A man whose eyes are on the ball sees it caught.
        if view.running and (handoff or view.noticed(CueKind.CAUGHT) or view.noticed(CueKind.SCRAMBLE)
                             or view.noticed(CueKind.BALL_THROWN)):
            return self._pursue(view)
        if handoff and not view.running and handoff.believed and view.carrier_id == view.passer_id \
                and view.time < handoff.noticed_at + self.FOOLED - 0.005 * self.ratings.awareness:
            # He bit on the fake: up toward the back until he sees no ball.
            back = view.agent(handoff.source_id).position
            return MoveAction(Vec2(max(back.x, view.line + 0.5), back.y))
        if not handoff and view.time > self.key_time and self._reads_run(view):
            back = next((a for a in view.visible_agents if a.role is Position.RB), None)
            if back and self.knows:     # he is on his way while the others are still reading
                soon = back.position + back.velocity * 0.7
                return MoveAction(Vec2(view.line + 1.5, soon.y))
            if back:
                # Over his gap if he has one, otherwise with the back.
                fit = self._fit()
                across = fit.y_now(view.agent) if fit else back.position.y + back.velocity.y * 0.4
                return MoveAction(Vec2(view.line + 3.0, across), 0.6)
        if view.ball_estimate:
            return self._play_ball(view)
        return None

    def _reads_run(self, view: PlayerView) -> bool:
        """Linemen firing out or pulling, instead of setting back, means run, for a man close enough to care."""
        if self.knows is not None:
            return self.knows
        me = view.me.position
        if me.x > view.line + 9 or abs(me.y - view.agent(view.passer_id).position.y) > 8:
            return False
        signs = 0
        for a in view.visible_agents:
            if a.role is not Position.OL:
                continue
            if abs(a.velocity.y) > 3.0:
                signs += 2      # a pulling lineman is the surest sign there is
            elif a.velocity.x > 0.7 or a.position.x > view.line - 0.45:
                signs += 1
        return signs >= 3

    def _bites_on_run(self, chance: float) -> bool:
        if self.knows is not None:
            return False
        return self.rng.random() < clamp(
            chance * self.BITE + 0.005 * (self.tendency("gamble") - 50) - 0.007 * (self.ratings.awareness - 74),
            0.03, 0.97)

    def _play_ball(self, view: PlayerView) -> Action:
        """Contest it if he can. Otherwise keep leverage, so a catch does not become a score."""
        (spot, eta), me = view.ball_estimate, view.me.position
        gap = (spot - me).length
        late = arrival_time(me, view.me.velocity, spot, top_speed(self.ratings)) - eta
        if late > 0.15 and gap > 3.5:
            across = abs(spot.y - me.y)
            return MoveAction(spot + Vec2(clamp(self.RALLY + self.WIDE * across, 0, 12), 0))
        return super()._play_ball(view)

    def _pursue(self, view: PlayerView) -> Action:
        me, him = view.me, view.agent(view.carrier_id)
        gap = (him.position - me.position).length
        if gap < self.TACKLE_RANGE:
            # Alone in space he breaks down; with help, or from behind, he goes full speed.
            chasing = me.position.x < him.position.x
            help_near = any(a.side.value == "defense" and (a.position - him.position).length < 3
                            for a in view.visible_agents)
            return TackleAction(him.id, controlled=not chasing and not help_near)
        if fold := self._fold_back(view, him):
            return fold
        top = top_speed(self.ratings)
        spot = him.position
        deep = me.position.x - him.position.x
        if me.position.x > view.line + self.LAST_LINE and deep > 1.5 and self._is_last_man(view):
            # The last line of defense lines up with the runner first and closes second. Coming
            # downhill while still off to the side leaves him a step short, then chasing.
            t = min(1.0, deep / max(him.velocity.x + 2.0, 3.0))
            across = him.position.y + him.velocity.y * t
            if abs(across - me.position.y) < min(9.0, 0.8 * top * t + 1.5):
                square = abs(across - me.position.y) < 1.2
                # Giving ground stops at the goal line.
                hold = min(max(view.line + self.LAST_LINE, him.position.x + self.CUSHION), GOAL_LINE - 1)
                return MoveAction(Vec2(min(hold, me.position.x) if square else me.position.x, across))
        for i in range(1, 31):      # the first place he can cut the runner off
            t = i * 0.1
            spot = self._expected(him, t)
            way = spot - me.position
            turn = 0.15 * (1 - me.velocity.dot(way.unit()) / top)
            if way.length / top + turn <= t:
                break
        return MoveAction(self._around(view, spot))

    def _fit(self) -> RunFit | None:
        return getattr(self.assignment, "fit", None) if self.USE_FITS else None

    def _fold_back(self, view: PlayerView, him: SeenAgent) -> Action | None:
        """The run is going past his gap: flow with it a step behind, in case it cuts back.

        A man whose gap the runner has not reached yet does not wait there. Holding everyone to a
        spot was tried, and left them standing while the run went by."""
        fit, me = self._fit(), view.me
        if not fit or not view.noticed(CueKind.HANDOFF) or view.noticed(CueKind.CAUGHT) \
                or him.position.x > view.line - 0.3 or me.position.x < view.line + 0.8:
            return None
        until = (view.line - him.position.x) / max(him.velocity.x, 2.0)
        if until < self.SHOWN:
            return None         # he has picked his hole, so go
        coming = him.position.y + him.velocity.y * min(until, 0.8)
        toward = 1.0 if him.velocity.y > 0 else -1.0
        if (coming - fit.y_now(view.agent)) * toward < self.LAG:
            return None
        return MoveAction(Vec2(max(view.line + self.FIT_DEPTH, him.position.x + 1.5),
                               coming - self.LAG * toward))

    @staticmethod
    def _is_last_man(view: PlayerView) -> bool:
        """Nobody behind him, on his part of the field, to clean up a miss."""
        me = view.me.position
        return not any(a.side.value == "defense" and a.position.x > me.x + 1.0
                       and abs(a.position.y - me.y) < 12 for a in view.visible_agents)

    def _around(self, view: PlayerView, goal: Vec2) -> Vec2:
        """Steer past the blockers between him and where he is going."""
        me = view.me.position
        way = (goal - me).unit()
        side = Vec2(-way.y, way.x)
        for a in sorted(view.visible_agents, key=lambda a: (a.position - me).length):
            gap = a.position - me
            ahead, off = gap.dot(way), gap.dot(side)
            if a.id != view.carrier_id and 0.2 < ahead < 2.0 and abs(off) < 0.9:
                return a.position + side * (-1.2 if off > 0 else 1.2)
        return goal

    @staticmethod
    def _expected(him: SeenAgent, t: float) -> Vec2:
        """A runner speeds up and turns upfield, so a good angle allows for both."""
        speed = him.velocity.length
        burst = max(0.0, ASSUMED_TOP_SPEED - speed) * (
            t - SPEED_TIME_CONSTANT * (1 - math.exp(-t / SPEED_TIME_CONSTANT)))
        way = (him.velocity + Vec2(3.0, 0)).unit()
        return him.position + him.velocity * (0.4 * t) + way * (speed * 0.6 * t + burst)
