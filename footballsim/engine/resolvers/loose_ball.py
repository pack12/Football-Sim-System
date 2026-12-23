"""A ball on the ground (diagram 12)."""
from __future__ import annotations

import math
import random

from ..actions import KickKind
from ..geometry import Vec2, in_bounds
from ..state import BallStatus, DisabledReason, PlayerAgent, PlayState, Side

REACH = 0.9
PILE_TIME = 0.7         # the men in the tackle are on the ground when it comes out
CROWDED = 2.2
BOUNCE_TIME = 0.4       # nobody controls it before this


def drop_ball(state: PlayState, carrier: PlayerAgent, rng: random.Random) -> None:
    ball, angle = state.ball, rng.uniform(-math.pi, math.pi)
    ball.status, ball.position, ball.height = BallStatus.LOOSE, carrier.position, 0.3
    ball.velocity = carrier.velocity * 0.4 + Vec2(math.cos(angle), math.sin(angle)) * rng.uniform(1, 5)
    for id in state.tackle.tackler_ids if state.tackle else ():
        state.disable(state.agents[id], PILE_TIME, DisabledReason.OFF_BALANCE)
    state.disable(carrier, PILE_TIME, DisabledReason.OFF_BALANCE)
    state.loose_since = state.time
    state.carrier_id, state.tackle = None, None


class LooseBallModel:
    def __init__(self, rng: random.Random):
        self.rng = rng

    def resolve(self, state: PlayState, dt: float) -> None:
        ball = state.ball
        if ball.status is not BallStatus.LOOSE:
            return
        ball.position = ball.position + ball.velocity * dt
        # A football does not roll true.
        ball.velocity = ball.velocity * 0.85 + Vec2(self.rng.gauss(0, 0.4), self.rng.gauss(0, 0.4))
        if not in_bounds(ball.position):
            self._end(state, None)
            return
        if state.time < state.loose_since + BOUNCE_TIME:
            return
        near = [a for a in state.agents.values() if (a.position - ball.position).length < REACH
                and state.time >= a.disabled_until and not self._too_soon(state, a)]
        self.rng.shuffle(near)
        for a in near:
            if self.rng.random() < 0.22 + 0.002 * a.effective_ratings.awareness:
                self._end(state, a)
                return

    @staticmethod
    def _too_soon(state: PlayState, a: PlayerAgent) -> bool:
        """The kicking team has to let an onside kick go ten yards."""
        return state.ball.kick is KickKind.ONSIDE and a.side is Side.OFFENSE \
            and state.ball.position.x < state.line + 10

    @staticmethod
    def _end(state: PlayState, by: PlayerAgent | None) -> None:
        """Out of bounds, the offense keeps it. A man with room to run gets up and goes; most
        recoveries are just fallen on."""
        lost = by is not None and by.side is Side.DEFENSE
        if lost:
            state.take_away(by, "kick" if state.ball.kick else "fumble")
            crowd = min((o.position - by.position).length for o in state.opponents(by))
            if state.returns and crowd > CROWDED and not state.ball.kick:
                state.log.add(state.time, "recovered", player=by.id, x=state.ball.position.x)
                state.ball.status, state.carrier_id = BallStatus.HELD, by.id
                state.taken_by = (by.id, "fumble")
                return
        state.log.add(state.time, "recovered", player=by.id if by else None, x=state.ball.position.x)
        state.end("fumble_lost" if lost else "fumble_recovered")
