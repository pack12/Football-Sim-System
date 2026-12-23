"""How bodies move: top speed, acceleration, cutting, turning the hips."""
from __future__ import annotations

import math
from dataclasses import replace

from ..actions import MoveAction
from ..assignments import ManCoverage
from ..geometry import Vec2, angle_between, clamp
from ..players import Ratings
from ..state import PlayState
from ..weapons import Hook, bend, has

SPEED_TIME_CONSTANT = 0.8       # seconds; about 4.6 s over 40 yards at 85 speed
BODY_GAP = 0.6                  # closest two players' centers can get
HAND_FIGHT_SPEED = 0.35
OFF_BALANCE_SPEED = 0.25
WRAPPED_SPEED = 0.3
WITH_BALL_SPEED = 0.94


def top_speed(r: Ratings) -> float:
    """Yards per second. 50 is 9.0, 85 is 10.4, 99 is 11.0 (about 22 mph)."""
    return 7.0 + 0.04 * r.speed


def cut_rate(r: Ratings) -> float:
    """Most braking or sideways acceleration, yards per second squared."""
    return 8.0 + 0.05 * r.agility


def facing_factor(facing: Vec2, direction: Vec2) -> float:
    """1.0 running forward, down to 0.62 in a backpedal."""
    turn = angle_between(facing, direction)
    return 1.0 - 0.38 * clamp((turn - math.pi / 4) / (3 * math.pi / 4), 0.0, 1.0)


def next_velocity(velocity: Vec2, wanted: Vec2, ratings: Ratings, dt: float) -> Vec2:
    top, cut = top_speed(ratings), cut_rate(ratings)
    change = wanted - velocity
    speed = velocity.length
    drive = max(0.0, top - speed) / SPEED_TIME_CONSTANT * dt
    if speed < 0.5:
        return velocity + change.limited(drive)
    ahead = velocity.unit()
    along = change.dot(ahead)
    sideways = change - ahead * along
    along = clamp(along, -cut * dt, drive)
    return velocity + (ahead * along + sideways.limited(cut * dt)).limited(cut * dt)


def wanted_velocity(position: Vec2, move: MoveAction, top: float) -> Vec2:
    gap = move.target_point - position
    # Never aim to cross the target within one step, so players settle instead of shaking.
    return gap.unit() * min(top * move.speed, gap.length / 0.15)


def arrival_time(position: Vec2, velocity: Vec2, point: Vec2, top: float) -> float:
    """Rough time to reach a point, including getting up to speed or turning around."""
    gap = point - position
    distance = gap.length
    lost = 1.0 - clamp(velocity.dot(gap.unit()) / top, -1.0, 1.0)
    return distance / top + SPEED_TIME_CONSTANT * lost * (1 - math.exp(-distance / (0.7 * top)))


class MovementModel:
    TURN_RATE = 7.5     # radians per second, so flipping the hips takes about 0.4 s

    def resolve(self, state: PlayState, dt: float) -> None:
        smothered = self._smothered(state)
        for agent in state.agents.values():
            move, r = agent.move, agent.effective_ratings
            if move is None or state.block_with(agent.id):      # BlockModel moves those
                continue
            quick = 1.0
            if agent.player.weapon:
                r = replace(r, speed=bend(state, agent, Hook.SPEED, r.speed))
                quick = bend(state, agent, Hook.BURST, 1.0)
            if agent.id in smothered:
                r = replace(r, speed=r.speed + smothered[agent.id], agility=r.agility + smothered[agent.id])
            wanted = wanted_velocity(agent.position, move, top_speed(r))
            agent.facing = self._turn(agent.facing, move.face or wanted, dt)
            wanted = wanted.limited(top_speed(r) * facing_factor(agent.facing, wanted))
            if state.running and agent.id == state.carrier_id:
                wanted = wanted * WITH_BALL_SPEED
            if state.time < agent.disabled_until:
                wanted = wanted * OFF_BALANCE_SPEED
            if state.fight_with(agent.id):
                wanted = wanted * HAND_FIGHT_SPEED
            if state.tackle and agent.id in (state.carrier_id, *state.tackle.tackler_ids):
                wanted = wanted * WRAPPED_SPEED
            before = agent.velocity
            agent.velocity = next_velocity(before, wanted, r, dt * quick)
            agent.position = agent.position + (before + agent.velocity) * (dt / 2)
        self._separate(state)

    @staticmethod
    def _smothered(state: PlayState) -> dict[str, float]:
        """Receivers an Eraser is running with, and what it costs them."""
        out = {}
        for d in state.agents.values():
            if d.player.weapon and has(d.player, Hook.SMOTHER) and isinstance(d.assignment, ManCoverage) and not state.running:
                man = state.agents[d.assignment.receiver_id]
                if (man.position - d.position).length < 3.5:
                    out[man.id] = bend(state, d, Hook.SMOTHER, 0.0)
        return out

    def _turn(self, facing: Vec2, toward: Vec2, dt: float) -> Vec2:
        if toward.length < 0.3:
            return facing
        delta = (toward.angle - facing.angle + math.pi) % (2 * math.pi) - math.pi
        angle = facing.angle + clamp(delta, -self.TURN_RATE * dt, self.TURN_RATE * dt)
        return Vec2(math.cos(angle), math.sin(angle))

    @staticmethod
    def _separate(state: PlayState) -> None:
        agents = list(state.agents.values())
        for i, a in enumerate(agents):
            for b in agents[i + 1:]:
                gap = b.position - a.position
                if gap.length < BODY_GAP:
                    push = (gap.unit() if gap.length > 1e-6 else Vec2(0, 1)) \
                        * ((BODY_GAP - gap.length) / 2)
                    a.position, b.position = a.position - push, b.position + push
