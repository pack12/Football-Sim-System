"""Run blocking (diagram 32), and any block thrown for a man running with the ball.

A run block moves a defender and stays between him and the ball. Nobody ever decides that a hole
opened: CarrierBrain looks at where the bodies ended up.
"""
from __future__ import annotations

import math
import random

from ..assignments import PassRush, Route, RunBlock
from ..geometry import Vec2, angle_between, clamp
from ..state import BlockEngagement, DisabledReason, PlayerAgent, PlayState, Side
from ..weapons import Hook, bend, has
from .fouls import FoulModel

CONTACT_RANGE = 1.15
ARMS = 0.75
SPREAD, PUSH = 40.0, 1.4     # how much one block differs from the next, in leverage and in drive
RATE = 23.0         # leverage a defender gains each second
START, LUCK = 28.5, 17.0     # leverage at contact, and how much it varies


def shed_edge(defender: PlayerAgent, blocker: PlayerAgent) -> float:
    """The defender's advantage, roughly -40 to +40."""
    d, b = defender.effective_ratings, blocker.effective_ratings
    mass = 0.07 * (defender.player.body.weight - blocker.player.body.weight)
    # Small, quick men are hard to hit square.
    slip = 0.25 * (d.agility - b.agility)
    return (0.5 * d.skill("power") + 0.3 * d.strength + 0.2 * d.awareness + mass + slip
            - 0.65 * b.skill("run_block") - 0.35 * b.strength)


class RunBlockModel:
    def __init__(self, rng: random.Random, fouls: FoulModel):
        self.rng = rng
        self.fouls = fouls

    def resolve(self, state: PlayState, dt: float) -> None:
        if state.carrier_id is None:
            state.blocks = [b for b in state.blocks if not b.run]
            return
        ball = state.agents[state.carrier_id]
        if ball.side is not Side.OFFENSE:
            return
        for blocker in state.agents.values():
            if self._can_block(state, blocker):
                self._try_contact(state, blocker, ball)
        for block in [b for b in state.blocks if b.run]:
            if any(b is block for b in state.blocks):       # Domino may just have ended it
                self._fight(state, block, ball, dt)
        for block in state.blocks:
            # On the tick they meet, both men have already moved under their own power.
            if block.run and block.started_at < state.time:
                self._move(state, block, ball, dt)

    @staticmethod
    def _can_block(state: PlayState, a: PlayerAgent) -> bool:
        if a.side is not Side.OFFENSE or a.id == state.carrier_id or state.time < a.disabled_until:
            return False
        job = isinstance(a.assignment, RunBlock) or (state.running and isinstance(a.assignment, Route))
        return job and state.block_with(a.id) is None

    def _try_contact(self, state: PlayState, blocker: PlayerAgent, ball: PlayerAgent) -> None:
        for d in state.opponents(blocker):
            gap = blocker.position - d.position
            if gap.length > CONTACT_RANGE or blocker.id in d.beaten or state.time < d.disabled_until:
                continue
            off = math.degrees(angle_between(gap, ball.position - d.position))
            if off > 115:       # that would be a block in the back
                continue
            current = state.block_with(d.id)
            if current:
                if current.run and len(current.blocker_ids) < 2 and blocker.block_target == d.id:
                    current.blocker_ids.append(blocker.id)
                    state.log.add(state.time, "double_team", rusher=d.id, blocker=blocker.id)
                    return
                continue
            # A receiver turning to block on the move rarely gets a square hit.
            loose = 22 if isinstance(blocker.assignment, Route) or state.returning else 0
            leverage = START + loose + 0.6 * shed_edge(d, blocker) + 0.3 * max(0.0, off - 25) + self.rng.gauss(0, LUCK)
            state.blocks.append(BlockEngagement(
                d.id, [blocker.id], clamp(leverage, 0, 90), state.time, state.time, run=True, fit=self.rng.gauss(0, 1)))
            state.log.add(state.time, "run_block", rusher=d.id, blocker=blocker.id)
            return

    def _fight(self, state: PlayState, block: BlockEngagement, ball: PlayerAgent, dt: float) -> None:
        d, blocker = state.agents[block.rusher_id], state.agents[block.blocker_ids[0]]
        rate = RATE + SPREAD * block.fit + 0.9 * shed_edge(d, blocker) + 6 * (state.time - block.started_at)
        if isinstance(blocker.assignment, Route) or state.returning:
            rate += 45
        if len(block.blocker_ids) > 1:
            rate -= bend(state, d, Hook.DOUBLE_HELP, 32)
        elif has(d.player, Hook.BLOCK):
            rate += bend(state, d, Hook.BLOCK, 0.0, blocker)
        if state.running:
            if ball.position.x > d.position.x + 1.0:
                rate += 90      # the ball is past him, so the blocker has to let him go
            elif (ball.position - d.position).length < 2.5:
                rate += 18
        block.leverage = max(0.0, block.leverage + rate * dt + self.rng.gauss(0, 30 * math.sqrt(dt)))
        if block.leverage < 15 and state.time > block.started_at + 0.2 and self._flattened(state, block, d):
            return
        if block.leverage < 100:
            return
        near = (ball.position - d.position).length < 4 and ball.position.x < d.position.x + 1
        if near and self.rng.random() < 0.05:
            self.fouls.call(state, "holding", blocker)
        state.blocks.remove(block)
        d.beaten += tuple(block.blocker_ids)
        for id in block.blocker_ids:
            state.disable(state.agents[id], 0.4, DisabledReason.OFF_BALANCE)
        state.log.add(state.time, "shed_block", rusher=d.id, blocker=blocker.id)

    @staticmethod
    def _flattened(state: PlayState, block: BlockEngagement, d: PlayerAgent) -> bool:
        """Only Domino puts a man on his back, and the man behind goes down with him."""
        for id in block.blocker_ids:
            blocker = state.agents[id]
            if blocker.player.weapon == "Domino" and bend(state, blocker, Hook.DRIVE, 0.0, d):
                state.blocks.remove(block)
                near = [o for o in state.opponents(blocker) if o is not d and state.time >= o.disabled_until
                        and (o.position - d.position).length < 4.5]
                fall = [d, *sorted(near, key=lambda o: (o.position - d.position).length)[:1]]
                for man in fall:
                    state.disable(man, 1.4, DisabledReason.OFF_BALANCE)
                    if other := state.block_with(man.id):
                        state.blocks.remove(other)
                state.log.add(state.time, "flattened", blocker=id, player=d.id)
                return True
        return False

    USE_FITS = True

    @staticmethod
    def _leverage_point(state: PlayState, d: PlayerAgent, ball: PlayerAgent) -> Vec2:
        """The ends set the edge: they work to the runner's outside so he cannot bounce it."""
        job = d.assignment
        if isinstance(job, PassRush) and ball.position.x < state.line + 1:
            wide = abs(job.start.y - state.agents[state.passer_id].position.y) > 3.5
            if wide and (d.position.y - ball.position.y) * job.outside > 0:
                return ball.position + Vec2(0, 2.0 * job.outside)
        fit = getattr(job, "fit", None)
        if fit and RunBlockModel.USE_FITS and ball.position.x < state.line - 0.3:
            # He keeps his head in his gap instead of being drawn out of it.
            mine = fit.y_now(state.agents.__getitem__)
            return Vec2(ball.position.x, clamp(ball.position.y, mine - 1.0, mine + 1.0))
        return ball.position

    @staticmethod
    def _move(state: PlayState, block: BlockEngagement, ball: PlayerAgent, dt: float) -> None:
        d, lead = state.agents[block.rusher_id], state.agents[block.blocker_ids[0]]
        free = block.leverage / 100
        drive = clamp(1.3 - 0.03 * shed_edge(d, lead) - PUSH * block.fit, -0.6, 3.2) + 0.9 * (len(block.blocker_ids) - 1)
        if has(d.player, Hook.DRIVE):
            drive = bend(state, d, Hook.DRIVE, drive, lead)
        shove = ((d.position - lead.position).unit() + Vec2(0.8, 0)).unit()
        fight = (RunBlockModel._leverage_point(state, d, ball) - d.position).unit()
        wanted = shove * (drive * (1 - 0.7 * free)) + fight * (2.6 * free)
        before = d.velocity
        d.velocity = before + (wanted - before).limited(14 * dt)
        d.position = d.position + (before + d.velocity) * (dt / 2)
        for i, id in enumerate(block.blocker_ids):
            b = state.agents[id]
            # He works to stay between his man and the ball, less well as he loses leverage.
            side = (b.position - d.position).unit() + fight * (0.25 * (1 - free))
            if i:       # the second man takes the other shoulder
                other = (lead.position - d.position).unit()
                side = side - other * 0.3
            place = d.position + side.unit() * ARMS
            old = b.velocity
            b.velocity = old + (((place - b.position) * (1 / 0.15)).limited(5.0) - old).limited(25 * dt)
            b.position = b.position + b.velocity * dt
            b.facing = (d.position - b.position).unit()
