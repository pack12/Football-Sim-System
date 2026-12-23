"""Pass block against pass rush (diagram 31) and stunt exchanges (diagram 28).

A block is a struggle over leverage, from 0 to 100. The rusher is free at 100. Where the two
bodies are when they meet matters as much as what they chose, so a tackle who sets short
against speed is late to the spot instead of losing a dice roll.
"""
from __future__ import annotations

import math
import random
from collections import Counter

from ..actions import RushMove, SetDepth
from ..assignments import Block, PassRush
from ..events import PressureCredit
from ..geometry import Vec2, angle_between, clamp
from ..state import BlockEngagement, DisabledReason, PlayerAgent, PlayState
from ..weapons import Hook, bend, has
from .fouls import FoulModel
from .movement import arrival_time, top_speed

CONTACT_RANGE = 1.15
HELP_RANGE = 1.5
ARMS = 0.75             # distance between engaged bodies
PRESSURE_LINE = 50.0    # rush_pressure that counts as a pressure

# Leverage at contact. Every move beats one kind of set and loses to another.
OPENING = {
    (RushMove.SPEED, SetDepth.SHORT): 8, (RushMove.SPEED, SetDepth.DEEP): -8,
    (RushMove.BULL, SetDepth.DEEP): 10, (RushMove.BULL, SetDepth.SHORT): -8,
    (RushMove.INSIDE, SetDepth.DEEP): 12, (RushMove.INSIDE, SetDepth.SHORT): -8,
}


class LineChemistry:
    """How many snaps each pair of linemen has played together. Belongs to the team."""

    def __init__(self, default_snaps: int = 300):
        self.default_snaps = default_snaps
        self.shared_snaps: Counter = Counter()

    def exchange_chance(self, a: str, b: str) -> float:
        snaps = self.default_snaps + self.shared_snaps[frozenset((a, b))]
        return 0.45 + 0.45 * snaps / (snaps + 300)


def move_edge(rusher: PlayerAgent, blocker: PlayerAgent, move: RushMove) -> float:
    """The rusher's rating advantage with one move. Roughly -30 to +30."""
    r, b = rusher.effective_ratings, blocker.effective_ratings
    reach = 60 * (rusher.player.body.arm_length - blocker.player.body.arm_length)
    if move is RushMove.BULL:
        mass = 0.10 * (rusher.player.body.weight - blocker.player.body.weight)
        return (0.6 * r.skill("power") + 0.4 * r.strength + mass + reach
                - 0.5 * b.skill("pass_block") - 0.5 * b.strength)
    # Feet matter for both men; a lineman's agility is lower, so his is measured from 60.
    return (0.65 * r.skill("finesse") + 0.35 * r.agility + reach
            - 0.75 * b.skill("pass_block") - 0.25 * (b.agility + 15))


class BlockModel:
    def __init__(self, rng: random.Random, fouls: FoulModel, chemistry: LineChemistry):
        self.rng = rng
        self.fouls = fouls
        self.chemistry = chemistry

    def resolve(self, state: PlayState, dt: float) -> None:
        rushers = [a for a in state.agents.values() if isinstance(a.assignment, PassRush)]
        if not rushers or not any(isinstance(a.assignment, Block) for a in state.agents.values()):
            return
        runner = state.agents.get(state.carrier_id)
        if runner is None or (state.running and runner.position.x > state.line - 1):
            state.blocks = [b for b in state.blocks if b.run]
            return
        qb = state.agents[state.passer_id]
        for rusher in rushers:
            self._exchange(state, rusher)
        self._start_blocks(state, rushers)
        for block in [b for b in state.blocks if not b.run]:
            self._fight(state, block, qb, dt)
        for block in [b for b in state.blocks if not b.run]:
            self._move(state, block, qb, dt)
        if state.carrier_id == qb.id and not state.running:
            self._update_pressure(state, rushers, qb, dt)

    # --- contact ----------------------------------------------------------

    def _start_blocks(self, state: PlayState, rushers: list[PlayerAgent]) -> None:
        for blocker in state.agents.values():
            job = blocker.assignment
            if not isinstance(job, Block) or state.time < blocker.disabled_until \
                    or state.block_with(blocker.id) or blocker.pass_set is None:
                continue
            for rusher in sorted(rushers, key=lambda r: (r.position - blocker.position).length):
                if blocker.block_target not in (None, rusher.id) or blocker.id in rusher.beaten:
                    continue
                gap = blocker.position - rusher.position
                off = math.degrees(angle_between(gap, job.protect_spot - rusher.position))
                current = state.block_with(rusher.id)
                if gap.length > (HELP_RANGE if current else CONTACT_RANGE) or off > 100:
                    continue
                if current is None:
                    self._contact(state, rusher, blocker, off)
                elif len(current.blocker_ids) < 2:
                    # The man whose job it is does the main work; the other one helps.
                    place = 0 if blocker.block_target == rusher.id else len(current.blocker_ids)
                    current.blocker_ids.insert(place, blocker.id)
                    state.log.add(state.time, "double_team", rusher=rusher.id, blocker=blocker.id)
                else:
                    continue
                break

    def _contact(self, state: PlayState, rusher: PlayerAgent, blocker: PlayerAgent, off: float) -> None:
        move, plan = rusher.rush_move, blocker.pass_set
        leverage = (24 + OPENING.get((move, plan.depth), 0) + 0.35 * move_edge(rusher, blocker, move)
                    + 0.28 * max(0.0, off - 15) - (8 if plan.expects is move else 0)
                    + self.rng.gauss(0, 8))
        if rusher.player.weapon:
            leverage += 0.15 * (bend(state, rusher, Hook.BLOCK, 0.0, blocker) if has(rusher.player, Hook.BLOCK) else 0.0)
        state.blocks.append(BlockEngagement(
            rusher.id, [blocker.id], clamp(leverage, 0, 90), state.time, state.time))
        state.log.add(state.time, "contact", rusher=rusher.id, blocker=blocker.id,
                      move=move.value, set=plan.depth.value)

    # --- the struggle -----------------------------------------------------

    def _fight(self, state: PlayState, block: BlockEngagement, qb: PlayerAgent, dt: float) -> None:
        rusher = state.agents[block.rusher_id]
        blockers = [state.agents[b] for b in block.blocker_ids]
        blocker = blockers[0]
        edge = move_edge(rusher, blocker, rusher.rush_move)
        rate = 13.5 + 0.38 * edge + 3.0 * (state.time - block.started_at)
        if len(blockers) > 1:
            rate -= bend(state, rusher, Hook.DOUBLE_HELP, 38)
        elif has(rusher.player, Hook.BLOCK):
            rate += bend(state, rusher, Hook.BLOCK, 0.0, blocker)
        # The blocker guards a spot. A quarterback who leaves it changes who has the angle.
        deep = blocker.assignment.protect_spot.x - qb.position.x
        if abs(rusher.assignment.start.y - blocker.assignment.protect_spot.y) > 3:
            rate += 6 * clamp(deep, -2, 3)
        else:
            rate -= 4 * clamp(deep, -2, 3)
        block.leverage += rate * dt + self.rng.gauss(0, 18 * math.sqrt(dt))
        if block.counter:
            self._counter(state, block, rusher, blocker, len(blockers))
        block.leverage = max(0.0, block.leverage)
        if block.leverage > 88 and len(blockers) == 1 and state.time < 3.0 and has(blocker.player, Hook.BLOCK):
            block.leverage = bend(state, blocker, Hook.BLOCK, block.leverage, rusher)
        if block.leverage >= 100:
            self._beaten(state, block, rusher, blocker)

    def _counter(self, state, block: BlockEngagement, rusher, blocker, count: int) -> None:
        move, block.counter = block.counter, None
        expected = blocker.pass_set.expects is move
        if expected or count > 1:
            change = -14.0
        else:
            change = self.rng.gauss(13 + 0.6 * move_edge(rusher, blocker, move), 12)
        rusher.rush_move, block.last_counter = move, state.time
        block.leverage += change
        state.log.add(state.time, "counter", rusher=rusher.id, blocker=blocker.id,
                      move=move.value, expected=expected, worked=change > 8)

    def _beaten(self, state, block: BlockEngagement, rusher, blocker) -> None:
        urge = 0.12 + 0.004 * (getattr(blocker.player.tendencies, "hold_when_beaten", 50) - 50)
        if self.rng.random() < clamp(urge, 0.02, 0.6):
            self.fouls.call(state, "holding", blocker)
            block.leverage = 70.0
            return
        state.blocks.remove(block)
        rusher.beaten += tuple(block.blocker_ids)
        for id in block.blocker_ids:
            state.disable(state.agents[id], 0.6, DisabledReason.OFF_BALANCE)
        qb = state.agents[state.passer_id]
        state.log.add(state.time, "rusher_free", rusher=rusher.id, blocker=blocker.id,
                      qb_too_deep=self._gave_up_edge(rusher, blocker, qb))

    @staticmethod
    def _gave_up_edge(rusher: PlayerAgent, blocker: PlayerAgent, qb: PlayerAgent) -> bool:
        spot = blocker.assignment.protect_spot
        return spot.x - qb.position.x > 1.0 and abs(rusher.assignment.start.y - spot.y) > 3

    # --- bodies -----------------------------------------------------------

    def _move(self, state: PlayState, block: BlockEngagement, qb: PlayerAgent, dt: float) -> None:
        rusher = state.agents[block.rusher_id]
        spot = state.agents[block.blocker_ids[0]].assignment.protect_spot
        free = block.leverage / 100
        out = rusher.assignment.outside
        goal = qb.position
        if rusher.rush_move is not RushMove.BULL and abs(rusher.position.y - spot.y) > 1.2:
            goal = goal + Vec2(0, out * 2.6 * (1 - free))   # ridden wide, past the pocket
        pace = 0.8 + 2.5 * free ** 1.3
        if len(block.blocker_ids) > 1:
            pace *= 0.5
        wanted = (goal - rusher.position).unit() * pace
        before = rusher.velocity
        rusher.velocity = before + (wanted - before).limited(14 * dt)
        rusher.position = rusher.position + (before + rusher.velocity) * (dt / 2)
        rusher.facing = (goal - rusher.position).unit()

        home = (spot - rusher.position).unit()
        for i, id in enumerate(block.blocker_ids):
            blocker = state.agents[id]
            # Beaten a little at a time: the blocker slides from in front of him to his side.
            swing = -out * free * 1.3 if i == 0 else out * 0.9
            if home.x < 0:
                swing = -swing
            c, s = math.cos(swing), math.sin(swing)
            place = rusher.position + Vec2(home.x * c - home.y * s, home.x * s + home.y * c) * ARMS
            pull = (place - blocker.position) * (1 / 0.15)
            old = blocker.velocity
            blocker.velocity = old + (pull.limited(5.0) - old).limited(25 * dt)
            blocker.position = blocker.position + blocker.velocity * dt
            blocker.facing = (rusher.position - blocker.position).unit()

    # --- stunts -----------------------------------------------------------

    def _exchange(self, state: PlayState, looper: PlayerAgent) -> None:
        stunt = looper.assignment.stunt
        if stunt is None or stunt.looper_id != looper.id or looper.id in state.exchanged:
            return
        crasher = state.agents[stunt.penetrator_id]
        side = looper.assignment.start.y - crasher.assignment.start.y
        if (looper.position.y - crasher.position.y) * side > 0:
            return      # they have not crossed yet
        state.exchanged.add(looper.id)
        mine = next((a for a in state.agents.values() if a.block_target == looper.id), None)
        his = next((a for a in state.agents.values() if a.block_target == crasher.id), None)
        if mine is None or his is None:
            return
        aware = (mine.effective_ratings.awareness + his.effective_ratings.awareness) / 2 - 74
        clean = self.rng.random() < clamp(
            self.chemistry.exchange_chance(mine.id, his.id) + 0.006 * aware, 0.05, 0.97)
        state.log.add(state.time, "exchange", looper=looper.id, penetrator=crasher.id,
                      blockers=[mine.id, his.id], clean=clean)
        if not clean:
            # Both stay with the crasher. The looper has nobody.
            state.disable(mine, 0.5, DisabledReason.OFF_BALANCE)
            mine.block_target = crasher.id
            return
        mine.block_target, his.block_target = crasher.id, looper.id
        block = state.block_with(crasher.id)
        if block and his.id in block.blocker_ids:
            block.blocker_ids.remove(his.id)
            if (mine.position - crasher.position).length < 2.2 and mine.id not in block.blocker_ids:
                block.blocker_ids.insert(0, mine.id)
                block.leverage = min(90.0, block.leverage + 8)
            if not block.blocker_ids:
                state.blocks.remove(block)

    # --- the quarterback --------------------------------------------------

    def _update_pressure(self, state, rushers, qb: PlayerAgent, dt: float) -> None:
        worst, by = 0.0, None
        for r in rushers:
            block = state.block_with(r.id)
            gap = (r.position - qb.position).length
            if block:
                felt = 100 * clamp(1.5 - gap / 1.7, 0, 1) \
                    * clamp((block.leverage - 30) / 50, 0.05, 1)
            else:
                eta = arrival_time(r.position, r.velocity, qb.position, top_speed(r.effective_ratings))
                felt = 100 * clamp(1.35 - eta / 0.75, 0, 1) if r.position.x < state.line + 0.5 else 0
            if felt > worst:
                worst, by = felt, r
        qb.rush_pressure = worst
        if worst >= PRESSURE_LINE:
            self.credit(state, by, qb)

    def credit(self, state: PlayState, rusher: PlayerAgent, qb: PlayerAgent) -> None:
        if any(c.rusher_id == rusher.id for c in state.log.pressure_credit):
            return
        block = state.block_with(rusher.id)
        missed = next((e for e in state.log.events if e.kind == "exchange"
                       and e.data["looper"] == rusher.id and not e.data["clean"]), None)
        won = next((e for e in state.log.events if e.kind == "rusher_free"
                    and e.data["rusher"] == rusher.id), None)
        # Only a pass set has a spot to protect. A receiver blocking on a scramble does not.
        deep = won.data["qb_too_deep"] if won else block is not None and not block.run \
            and self._gave_up_edge(rusher, state.agents[block.blocker_ids[0]], qb)
        if missed and not rusher.beaten:
            fault = tuple(missed.data["blockers"])
        elif deep:
            fault = (qb.id,)
        else:
            fault = (rusher.beaten or tuple(block.blocker_ids if block else ()))[:1]
        state.log.pressure_credit.append(PressureCredit(rusher.id, fault, round(state.time, 3)))
        state.log.add(state.time, "pressure", rusher=rusher.id, at_fault=list(fault))
