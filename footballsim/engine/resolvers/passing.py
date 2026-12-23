"""Throwing, ball flight and the catch contest (diagrams 12 and 29)."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

from ..actions import CatchStyle, ThrowAction
from ..assignments import ManCoverage, PassRush
from ..geometry import BACK_LINE, FIELD_WIDTH, Vec2, clamp
from ..state import Ball, BallStatus, PlayerAgent, PlayState, Side
from ..weapons import Hook, bend, has, note, own
from .fouls import FoulModel

GRAVITY = 10.72         # yards per second squared
RELEASE_HEIGHT = 2.2
CATCH_HEIGHT = 1.5
SUBSTEP = 0.01          # a bullet covers 2.5 yards in one 0.1 s step
CONTACT_RANGE = 1.15
GATHER = 0.15           # speed a receiver keeps through the catch
WILD = 2.55             # how much worse a throw gets with a less accurate arm
NEAR, FAR = 0.45, 0.8   # and with distance


@dataclass(frozen=True)
class Reach:
    radius: float
    low: float
    high: float         # added to the player's own standing reach
    hands: float        # multiplier on a clean catch


REACH = {
    CatchStyle.BODY: Reach(0.6, 0.2, -0.7, 0.98),
    CatchStyle.HANDS: Reach(1.15, 0.2, 0.1, 1.0),
    CatchStyle.HIGH_POINT: Reach(1.0, 1.5, 0.9, 0.94),
    CatchStyle.DIVE: Reach(1.9, 0.0, -1.3, 0.78),
}


def fly(ball: Ball, dt: float) -> tuple[Vec2, float]:
    """Where the ball will be after dt."""
    return (ball.position + ball.velocity * dt,
            ball.height + ball.climb * dt - GRAVITY * dt * dt / 2)


def time_to_height(ball: Ball, height: float) -> float:
    """Seconds until the ball comes down through a height; 0 if it is already below."""
    under = ball.climb ** 2 + 2 * GRAVITY * (ball.height - height)
    return max(0.0, (ball.climb + math.sqrt(under)) / GRAVITY) if under > 0 else 0.0


def catch_point(ball: Ball) -> tuple[Vec2, float]:
    """True spot and time to go where the ball comes down to chest height."""
    height = CATCH_HEIGHT if ball.height > CATCH_HEIGHT or ball.climb > 0 else 0.3
    eta = time_to_height(ball, height)
    return ball.position + ball.velocity * eta, eta


class PassModel:
    def __init__(self, rng: random.Random, fouls: FoulModel | None = None):
        self.rng = rng
        self.fouls = fouls or FoulModel(rng)

    # --- throwing ---------------------------------------------------------

    def launch(self, action: ThrowAction, qb: PlayerAgent, state: PlayState) -> None:
        r = qb.effective_ratings
        gap = action.target_point - qb.position
        distance = gap.length
        wild = (WILD - 0.0165 * r.skill("accuracy")) * (1 + 0.009 * bend(state, qb, Hook.PRESSURE, qb.rush_pressure))
        # Twice as far is more than twice as hard.
        fade = NEAR + FAR * distance / 20
        wild *= bend(state, qb, Hook.DISTANCE_MISS, fade) if distance > 25 else fade
        deep = 0.12 + 0.048 * distance * wild
        wide = 0.10 + 0.035 * distance * wild
        ahead = gap.unit()
        across = Vec2(-ahead.y, ahead.x)
        spot = (action.target_point + ahead * self.rng.gauss(0, deep)
                + across * self.rng.gauss(0, wide))
        path = spot - qb.position
        flight = path.length / action.velocity
        ball = state.ball
        ball.position, ball.height = qb.position, RELEASE_HEIGHT
        ball.velocity = path * (1 / flight)
        ball.climb = (CATCH_HEIGHT - RELEASE_HEIGHT) / flight + GRAVITY * flight / 2
        ball.status = BallStatus.IN_AIR
        state.carrier_id = None
        ball.batted = self._batted(state)
        for d in state.opponents(qb):       # a grab before the ball is even gone
            if isinstance(d.assignment, ManCoverage) and self.rng.random() < 0.027 * (1.5 - 0.01 * d.effective_ratings.awareness) \
                    and (state.agents[d.assignment.receiver_id].position - d.position).length < 2.5:
                self.fouls.call(state, "illegal_contact", d)
        for a in state.opponents(qb):       # too late to pull up
            if (a.position - qb.position).length < 3.0 and state.block_with(a.id) is None \
                    and self.rng.random() < 0.50 - 0.0038 * a.effective_ratings.awareness:
                self.fouls.call(state, "roughing_passer", a)

    def _batted(self, state: PlayState) -> tuple[str, float] | None:
        """Does a rusher in the throwing lane get a hand up?"""
        ball, way = state.ball, state.ball.velocity.unit()
        for a in state.agents.values():
            if not isinstance(a.assignment, PassRush):
                continue
            gap = a.position - ball.position
            along = gap.dot(way)
            if 0.8 < along < 8 and (gap - way * along).length < own(a.player, Hook.BAT_LANE, 0.6):
                when = along / ball.velocity.length
                if fly(ball, when)[1] < own(a.player, Hook.BAT_REACH, 3.0) \
                        and self.rng.random() < own(a.player, Hook.BAT, 0.05):
                    if a.player.weapon:
                        note(state, a)
                    return a.id, when
        return None

    # --- flight -----------------------------------------------------------

    def resolve(self, state: PlayState, dt: float) -> None:
        if state.ball.status is not BallStatus.IN_AIR or state.ball.kick:
            return
        ball = state.ball
        if ball.batted:
            id, when = ball.batted
            if when < dt:
                ball.batted = None
                self._lose_ball(state, state.agents[id], *fly(ball, when), 0.4, "batted")
                return
            ball.batted = (id, when - dt)
        for when, agent, miss in self._attempts(state, dt):
            agent.catch_tried = True
            if self.rng.random() >= self._reach_chance(agent, miss):
                continue
            spot, height = fly(ball, when)
            self._resolve_touch(state, agent, spot, height)
            return      # the play is over, or the ball is tipped onto a new path
        ball.position, ball.height = fly(ball, dt)
        ball.climb -= GRAVITY * dt
        if ball.height <= 0.05:
            state.log.add(state.time, "ball_landed", x=ball.position.x, y=ball.position.y)
            state.end("incomplete")

    def _attempts(self, state: PlayState, dt: float) -> list[tuple[float, PlayerAgent, float]]:
        """(time, agent, miss distance) for everyone whose best chance comes in this step."""
        found = []
        for agent in state.agents.values():
            if agent.catch is None or agent.catch_tried or state.time < agent.disabled_until:
                continue
            when, miss = self.path_crosses(state.ball, agent)
            if when < dt and miss <= self._radius(agent):
                # Skill and length win the race to a ball two players reach together.
                r = agent.effective_ratings
                early = 0.2 * has(agent.player, Hook.INTERCEPT) + 0.0012 * (r.skill("traffic") - 70) + 0.08 * (agent.player.body.height - 2)
                found.append((when - early + self.rng.gauss(0, 0.03), when, agent, miss))
        return [(when, agent, miss) for _, when, agent, miss in sorted(found, key=lambda f: f[0])]

    def path_crosses(self, ball: Ball, agent: PlayerAgent) -> tuple[float, float]:
        """Time and miss distance of the ball's closest pass over the next 0.4 s."""
        reach = REACH[agent.catch.style]
        body = agent.player.body
        jump = agent.effective_ratings.skill("jumping") / 80 + own(agent.player, Hook.JUMP, 0.0)
        top = body.height + body.arm_length * 0.75 + reach.high * (jump if reach.high > 0.5 else 1)
        best_time, best_miss = 0.0, math.inf
        for i in range(41):
            t = i * SUBSTEP
            spot, height = fly(ball, t)
            if height < 0:
                break
            flat = (spot - (agent.position + agent.velocity * t)).length
            miss = flat + max(0.0, reach.low - height) * 2 + max(0.0, height - top) * 2
            if miss < best_miss:
                best_time, best_miss = t, miss
        return best_time, best_miss

    @staticmethod
    def _radius(agent: PlayerAgent) -> float:
        radius = REACH[agent.catch.style].radius
        return own(agent.player, Hook.REACH, radius) if agent.side is Side.DEFENSE else radius

    def _reach_chance(self, agent: PlayerAgent, miss: float) -> float:
        stretch = miss / self._radius(agent)
        return clamp(1.0 - 0.7 * stretch ** 3, 0.0, 1.0)

    # --- the contest ------------------------------------------------------

    def _resolve_touch(self, state: PlayState, agent: PlayerAgent, spot: Vec2, height: float) -> None:
        rival, gap = min(((o, (o.position - agent.position).length)
                          for o in state.opponents(agent)), key=lambda p: p[1])
        contested = gap < CONTACT_RANGE
        state.log.add(state.time, "touch", player=agent.id, style=agent.catch.style.value,
                      contested=contested, gap=round(gap, 2))
        # A defender who never turned around often gets there early.
        early = 1.0 if rival.catch is None else 0.85
        if contested and agent.side is Side.OFFENSE and self.rng.random() < 0.05:
            self.fouls.call(state, "offensive_interference", agent)
        if contested and agent.side is Side.OFFENSE \
                and self.rng.random() < early * (1.5 - 0.01 * rival.effective_ratings.awareness):
            self.fouls.call(state, "pass_interference", rival)
        hands = self._hands_chance(agent, contested, state.ball)
        if agent.side is Side.DEFENSE:
            hands = bend(state, agent, Hook.INTERCEPT, hands)
        elif contested:
            hands = bend(state, agent, Hook.CONTEST, hands)
        if self.rng.random() >= hands:
            tips = 0.45 if agent.side is Side.DEFENSE else 0.15
            self._lose_ball(state, agent, spot, height, tips,
                            "broken_up" if agent.side is Side.DEFENSE else "drop")
            return
        if contested and self.rng.random() >= (bend(state, agent, Hook.CONTEST, self._hold_chance(agent, rival, gap))
                                               if agent.side is Side.OFFENSE else self._hold_chance(agent, rival, gap)):
            self._lose_ball(state, rival, spot, height, 0.15, "broken_up")
            return
        if not self._feet_in_bounds(agent):
            state.end("incomplete")
            state.log.add(state.time, "out_of_bounds", player=agent.id)
            return
        ball = state.ball
        ball.position, ball.height, ball.velocity = agent.position, 1.2, Vec2()
        state.carrier_id = agent.id
        ball.status = BallStatus.HELD
        agent.velocity = agent.velocity * GATHER    # gathering it in costs him a step
        reason = "catch" if agent.side is Side.OFFENSE else "interception"
        state.log.add(state.time, reason, player=agent.id, x=agent.position.x, y=agent.position.y,
                      contested=contested)
        if agent.side is Side.DEFENSE:
            state.take_away(agent, "interception")
            if state.returns:
                state.taken_by = (agent.id, "interception")
                return
        if state.stop_at_catch or agent.side is Side.DEFENSE:
            state.end(reason)

    @staticmethod
    def _hands_chance(agent: PlayerAgent, contested: bool, ball: Ball) -> float:
        catching = agent.effective_ratings.skill("catching")
        base = 0.90 + 0.0012 * catching if agent.side is Side.OFFENSE else 0.02 + 0.0035 * catching
        if contested and agent.side is Side.OFFENSE:
            base -= 0.08
        if ball.tipped:
            base -= 0.15
        heat = 0.004 * max(0.0, ball.velocity.length - 22)
        return clamp(base * REACH[agent.catch.style].hands - heat, 0.02, 0.99)

    @staticmethod
    def _hold_chance(agent: PlayerAgent, rival: PlayerAgent, gap: float) -> float:
        a, b = agent.effective_ratings, rival.effective_ratings
        edge = 0.006 * (a.skill("traffic") - b.skill("traffic")) + 0.002 * (a.strength - b.strength)
        tight = clamp((CONTACT_RANGE - gap) / (CONTACT_RANGE - 0.6), 0, 1)
        # A rival who never saw the ball can only play the receiver's hands.
        looking = 0.12 if rival.catch is not None else 0.0
        return clamp(0.90 - 0.24 * tight - looking + edge, 0.15, 0.97)

    def _lose_ball(self, state: PlayState, by: PlayerAgent, spot: Vec2, height: float,
                   tip_chance: float, kind: str) -> None:
        state.log.add(state.time, kind, player=by.id)
        ball = state.ball
        ball.position, ball.height = spot, height
        if self.rng.random() >= tip_chance:
            state.end("incomplete")
            return
        angle = self.rng.uniform(-math.pi, math.pi)
        ball.velocity = ball.velocity * 0.15 + Vec2(math.cos(angle), math.sin(angle)) * 2.0
        ball.climb = self.rng.uniform(0.0, 3.5)
        ball.tipped = True
        for a in state.agents.values():     # everyone reacts to the new path
            a.catch, a.catch_tried = None, False
        state.log.add(state.time, "tipped", player=by.id)

    def _feet_in_bounds(self, agent: PlayerAgent) -> bool:
        edge = min(agent.position.y, FIELD_WIDTH - agent.position.y)
        edge = min(edge, BACK_LINE - agent.position.x)
        if edge <= 0:
            return False
        if edge >= 0.8:
            return True
        control = 0.004 * agent.effective_ratings.agility
        return self.rng.random() < 0.45 + control + 0.3 * edge
