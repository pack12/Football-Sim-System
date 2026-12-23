"""Punts, kickoffs and field goals: the flight, the block, the catch, the roll (diagrams 12 and 16).

Kickoffs follow the 2025 NFL rules: the ball has to come down between the 20 and the goal line, and
nobody but the returners moves until it lands or is caught.
"""
from __future__ import annotations

import math
import random

from ..actions import KickKind
from ..assignments import CoverLane
from ..geometry import BACK_LINE, FIELD_WIDTH, GOAL_LINE, Vec2, clamp, in_bounds
from ..state import BallStatus, PlayerAgent, PlayState, Side
from .passing import GRAVITY, fly

UPRIGHT, CROSSBAR = 3.08, 3.33      # half the width between them, and the height
LANDING_ZONE = 80.0
HANDS = 1.9                         # as high as he catches a kick, in yards
FIELD_RANGE = 1.2                   # how close the returner has to be
KICK_HEIGHT = 0.6
ONSIDE_HOP = 0.85


class KickModel:
    def __init__(self, rng: random.Random):
        self.rng = rng

    # --- off the foot -----------------------------------------------------

    def launch(self, kind: KickKind, target: Vec2, kicker: PlayerAgent, state: PlayState) -> None:
        r, ball = kicker.effective_ratings, state.ball
        ball.position, ball.height, ball.kick = kicker.position + Vec2(0.5, 0), KICK_HEIGHT, kind
        state.carrier_id = None
        way, leg = target - ball.position, r.skill("leg")
        skill = 1 - 0.012 * (r.skill("kick_accuracy") - 75)
        if kind is KickKind.ONSIDE:
            ball.status, ball.height = BallStatus.LOOSE, 0.2
            ball.velocity = way * (0.15 * self.rng.gauss(1.0, 0.10)) * 10
            # It is kicked into the ground to pop up, and nobody controls it until it comes down.
            state.loose_since = state.time + max(0.3, self.rng.gauss(ONSIDE_HOP, 0.3))
            return
        far, hang, wide = way.length, 0.0, 0.0
        if kind is KickKind.FIELD_GOAL:
            most = 65.5 + 0.28 * (leg - 75) + self.rng.gauss(0, 2.0)     # carry, not range
            far, hang = most, 2.6
            wide = math.radians(self.rng.gauss(0, 2.95 * skill))
        elif kind is KickKind.PUNT:
            far = min(far, 60 + 0.25 * (leg - 75)) * self.rng.gauss(1.0, 0.07 * skill)
            hang = clamp(self.rng.gauss(4.35 + 0.012 * (leg - 75), 0.28), 3.2, 5.3)
            wide = math.radians(self.rng.gauss(0, 4.0 * skill))
        else:
            far = far * self.rng.gauss(1.0, 0.045 * skill)
            hang = self.rng.gauss(3.9, 0.2)
            wide = math.radians(self.rng.gauss(0, 3.5 * skill))
        c, s = math.cos(wide), math.sin(wide)
        flat = way.unit()
        ball.velocity = Vec2(flat.x * c - flat.y * s, flat.x * s + flat.y * c) * (far / hang)
        ball.climb = GRAVITY * hang / 2
        ball.status = BallStatus.IN_AIR
        self._block(state, kicker)

    def _block(self, state: PlayState, kicker: PlayerAgent) -> None:
        """A rusher has to be in the path of the ball while it is still low."""
        ball, way = state.ball, state.ball.velocity.unit()
        for a in state.opponents(kicker):
            gap = a.position - ball.position
            along = gap.dot(way)
            if not 0.3 < along < 9 or (gap - way * along).length > 0.9:
                continue
            height = fly(ball, along / ball.velocity.length)[1]
            reach = a.player.body.height + 0.75 * a.player.body.arm_length + 0.35
            blocked = state.block_with(a.id)
            chance = 0.12 * (blocked.leverage / 100) ** 2 if blocked else 0.55
            if height < reach and self.rng.random() < chance:
                state.log.add(state.time, "kick_blocked", player=a.id, x=a.position.x)
                ball.status, ball.position, ball.height, ball.kick = BallStatus.LOOSE, a.position, 0.3, None
                ball.velocity = way * -6 + Vec2(self.rng.gauss(0, 2), self.rng.gauss(0, 3))
                state.loose_since = state.time
                return

    # --- flight and roll --------------------------------------------------

    def resolve(self, state: PlayState, dt: float) -> None:
        ball = state.ball
        if ball.kick is None or ball.status is not BallStatus.IN_AIR:
            return
        if ball.kick is KickKind.FIELD_GOAL:
            self._field_goal(state, dt)
            return
        start, high = ball.position, ball.height
        if ball.rolling:
            ball.position = ball.position + ball.velocity * dt
            ball.velocity = ball.velocity * 0.86 + Vec2(self.rng.gauss(0, 0.5), self.rng.gauss(0, 0.5))
        else:
            ball.position, ball.height = fly(ball, dt)
            ball.climb -= GRAVITY * dt
        if self._fielded(state, start, high):
            return
        if not ball.rolling and ball.height <= 0.05:
            self._land(state)
        if state.is_dead:
            return
        if ball.position.x >= GOAL_LINE and ball.height < 1.5:
            state.end("touchback")
        elif not in_bounds(ball.position) and ball.height < 6:
            state.log.add(state.time, "kick_out", x=min(ball.position.x, GOAL_LINE))
            state.end("kick_out")
        elif ball.rolling and ball.kick is KickKind.PUNT:
            self._down_it(state)

    def _land(self, state: PlayState) -> None:
        ball = state.ball
        ball.height, ball.climb, ball.rolling = 0.1, 0.0, True
        state.log.add(state.time, "kick_landed", x=ball.position.x, y=ball.position.y)
        # It may bounce either way.
        ball.velocity = ball.velocity * clamp(self.rng.gauss(0.45, 0.3), -0.3, 1.0)
        if ball.kick is KickKind.KICKOFF and ball.position.x < LANDING_ZONE:
            state.end("short_kick")

    def _fielded(self, state: PlayState, start: Vec2, high: float) -> bool:
        """The returner gets his hands on it. A kick comes down so fast that it can pass a man between two steps,
        so what counts is the whole way since the last one."""
        ball = state.ball
        way = [start + (ball.position - start) * (i / 5) for i in range(1, 6) if high + (ball.height - high) * (i / 5) <= HANDS]
        for a in state.agents.values():
            if a.catch is None or a.side is not Side.DEFENSE or state.time < a.disabled_until \
                    or min(((a.position - at).length for at in way), default=99.0) > FIELD_RANGE:
                continue
            muff = 0.022 - 0.0002 * a.effective_ratings.skill("catching") + (0.03 if ball.rolling else 0)
            ball.kick, ball.rolling = None, False
            if self.rng.random() < muff:
                state.log.add(state.time, "muff", player=a.id, x=a.position.x)
                ball.status, ball.height = BallStatus.LOOSE, 0.3
                ball.velocity = Vec2(self.rng.gauss(0, 3), self.rng.gauss(0, 3))
                state.loose_since = state.time
                state.disable(a, 0.5, None)
                return True
            state.log.add(state.time, "kick_caught", player=a.id, x=a.position.x, y=a.position.y,
                          fair=a.fair_catch)
            state.take_away(a, "kick_caught")
            ball.status, ball.height, state.carrier_id = BallStatus.HELD, 1.2, a.id
            if a.fair_catch:
                state.end("fair_catch")
            else:
                state.taken_by = (a.id, "kick_caught")
            return True
        return False

    @staticmethod
    def _down_it(state: PlayState) -> None:
        ball = state.ball
        near = [a for a in state.agents.values() if isinstance(a.assignment, CoverLane)
                and (a.position - ball.position).length < 1.0]
        if near or ball.velocity.length < 0.7:
            state.log.add(state.time, "downed", player=near[0].id if near else None, x=ball.position.x)
            state.end("downed")

    def _field_goal(self, state: PlayState, dt: float) -> None:
        ball = state.ball
        gone = (BACK_LINE - ball.position.x) / max(ball.velocity.x, 0.1)
        if gone <= dt:
            at, height = fly(ball, gone)
            ball.position, ball.height = at, height
            good = abs(at.y - FIELD_WIDTH / 2) < UPRIGHT and height > CROSSBAR
            state.log.add(state.time, "field_goal" if good else "missed", why="" if good else
                          "short" if height <= CROSSBAR else "wide left" if at.y > FIELD_WIDTH / 2 else "wide right")
            state.end("field_goal" if good else "missed_field_goal")
            return
        ball.position, ball.height = fly(ball, dt)
        ball.climb -= GRAVITY * dt
        if ball.height <= 0:
            state.log.add(state.time, "missed", why="short")
            state.end("missed_field_goal")


def field_goal_chance(distance: float, leg: float = 76, accuracy: float = 77) -> float:
    """What a coach thinks a kick is worth: the same physics as KickModel, without the luck.
    `distance` is the official one, from the spot of the kick to the uprights."""
    wide = math.degrees(math.atan2(UPRIGHT, distance)) / (2.95 * (1 - 0.012 * (accuracy - 75)))
    straight = math.erf(wide / math.sqrt(2))
    # Carry at which the ball still clears the bar.
    hang, climb = 2.6, GRAVITY * 2.6 / 2
    t = (climb + math.sqrt(climb ** 2 - 2 * GRAVITY * (CROSSBAR - KICK_HEIGHT))) / GRAVITY
    spare = (65.5 + 0.28 * (leg - 75)) * t / hang - distance
    return 0.985 * straight * (0.5 + 0.5 * math.erf(spare / 2.0 / math.sqrt(2)))
