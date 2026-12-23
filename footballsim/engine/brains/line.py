"""Pass rushers and pass blockers."""
from __future__ import annotations

import math

from ..actions import (Action, ClimbAction, MoveAction, PassSetAction, RushMove,
                       RushMoveAction, SetDepth, TackleAction)
from ..assignments import Block, PassRush, RunBlock
from ..geometry import FIELD_WIDTH, Vec2, clamp
from ..memory import Habit
from ..state import Cue, CueKind
from ..view import PlayerView, SeenAgent
from .base import Brain
from .defender import DefenderBrain


class PassRushBrain(DefenderBrain):
    """Picks a move for the blocker he expects, then counters when he is stuck."""
    assignment: PassRush

    def __init__(self, *args):
        super().__init__(*args)
        self.move: RushMove | None = None
        self.next_counter = self.rng.uniform(0.5, 1.1)
        self.turned = False     # a looper who has come around his partner

    def notice_delay(self, cue: Cue, fooled: bool) -> float:
        return max(0.08, self.rng.gauss(0.32 - 0.002 * self.ratings.awareness, 0.03))

    def decide(self, view: PlayerView) -> Action:
        me, job = view.me, self.assignment
        if self.move is None:
            self.move = self._opening(view)
            return RushMoveAction(self.move)
        if view.noticed(CueKind.SNAP) is None:
            return MoveAction(me.position, 0.0)
        if not me.block and (reaction := self.react(view)):
            return reaction
        if not me.block and view.carrier_id == view.passer_id and \
                (view.agent(view.passer_id).position - me.position).length < 1.4:
            return TackleAction(view.passer_id, controlled=False)
        if me.block and me.block.run:
            return MoveAction(view.agent(view.carrier_id or view.passer_id).position)
        if me.block and me.block.since_counter > self.next_counter and me.block.leverage < 85:
            self.next_counter = self.rng.uniform(0.7, 1.3)
            self.move = self._pick({m: 1.0 for m in RushMove if m is not self.move})
            return RushMoveAction(self.move)
        looping = job.stunt and job.stunt.looper_id == self.id and me.position.x > view.line
        return MoveAction(self._aim(view), 0.8 if looping else 1.0)     # tight turn, not a wide one

    def believes_cue(self, cue: Cue) -> bool:
        return cue.real or (cue.kind is CueKind.HANDOFF and self._bites_on_run(0.45))

    def _play_ball(self, view: PlayerView) -> Action:
        return MoveAction(view.ball_estimate[0], 0.7)       # turn and chase

    def _pick(self, weights: dict[RushMove, float]) -> RushMove:
        """Lean toward what he is good at and what he likes."""
        r = self.ratings
        lean = 0.03 * (r.skill("finesse") - r.skill("power")) \
            + 0.03 * (self.tendency("speed_over_power") - 50)
        inside_man = abs(self.assignment.start.y - self._middle) < 3
        for m in weights:
            weights[m] *= math.exp(-lean / 2 if m is RushMove.BULL else lean / 2)
            if m is RushMove.SPEED and inside_man:
                weights[m] *= 0.5
        return self.rng.choices(list(weights), list(weights.values()))[0]

    _middle = FIELD_WIDTH / 2

    def _opening(self, view: PlayerView) -> RushMove:
        stunt = self.assignment.stunt
        if stunt:   # the crasher has to win the gap, not the man
            return RushMove.BULL if stunt.penetrator_id == self.id else RushMove.SWIM
        weights = {RushMove.SPEED: 1.0, RushMove.BULL: 0.9, RushMove.INSIDE: 0.4, RushMove.SWIM: 0.4}
        across = min((a for a in view.visible_agents if a.side.value == "offense"),
                     key=lambda a: (a.position - view.me.position).length)
        sets = self.memory.expect(Habit.PASS_SET, across.id)
        weights[RushMove.SPEED] *= (3 * sets[SetDepth.SHORT]) ** 1.5
        weights[RushMove.BULL] *= (3 * sets[SetDepth.DEEP]) ** 1.5
        weights[RushMove.INSIDE] *= (3 * sets[SetDepth.DEEP]) ** 1.5
        return self._pick(weights)

    def _aim(self, view: PlayerView) -> Vec2:
        me, job = view.me, self.assignment
        qb = view.agent(view.passer_id).position
        if job.stunt and job.stunt.looper_id == self.id:
            # He turns upfield as soon as he has cleared his partner.
            behind = view.agent(job.stunt.penetrator_id).position.y
            side = 1.0 if job.start.y > job.partner_y else -1.0
            self.turned = self.turned or (me.position.y - behind) * side < -0.3
            if not self.turned:
                if view.time < job.stunt.loop_time:
                    return job.start
                return Vec2(view.line + 0.8, job.partner_y - side * 0.6)
            return self._around(view, qb)
        if me.position.x > view.line - 2.2 and not me.block:
            if job.stunt:
                return Vec2(view.line - 1.6, job.start.y * 0.4 + job.partner_y * 0.6)
            if self.move is RushMove.INSIDE:
                return Vec2(view.line - 2.6, job.start.y - job.outside * 1.7)
            if self.move is not RushMove.BULL:
                return Vec2(view.line - 3.0, job.start.y + job.outside * 0.2)
        return qb if me.block else self._around(view, qb)


class PassBlockBrain(Brain):
    """Gets between his man and the spot. With no man, he helps and looks for work."""
    assignment: Block

    def __init__(self, *args):
        super().__init__(*args)
        self.plan: PassSetAction | None = None
        self.counters_seen = 0
        self.spotted: dict[str, float] = {}
        self.feel = 0.0

    def notice_delay(self, cue: Cue, fooled: bool) -> float:
        return max(0.0, self.rng.gauss(0.10, 0.03))     # he knows the count

    def decide(self, view: PlayerView) -> Action:
        me = view.me
        if self.plan is None:
            self.plan = self._choose_set(view)
            return self.plan
        if view.noticed(CueKind.SNAP) is None:
            return MoveAction(me.position, 0.0, face=Vec2(1, 0))
        if view.running or view.ball_estimate:
            return MoveAction(me.position, 0.3)
        if self.assignment.fake_run and not me.block:
            back = self.assignment.target_id is None and self.assignment.help_id is None
            if view.time < (0.7 if back else 0.55):
                return MoveAction(self.assignment.fake_run, 0.7 if back else 0.5)
        if me.block_target is None and (loose := self._look_for_work(view)):
            if me.block:
                return ClimbAction(loose)
            return MoveAction(self._in_front_of(view, loose, 0.4), face=Vec2(1, 0))
        if me.block:
            # After contact the opening guess is spent; now he guesses the counter.
            if self.counters_seen == 0 or me.block.since_counter < self.feel:
                self.counters_seen += 1
                self.feel = me.block.since_counter
                self.plan = PassSetAction(self.plan.depth, self._guess(
                    Habit.COUNTER, me.block_target or self.assignment.help_id))
                return self.plan
            self.feel = me.block.since_counter
        man = me.block_target or self.assignment.help_id
        if man is None:     # a back in protection waits beside the quarterback and scans
            spot = self.assignment.protect_spot
            side = 1.0 if me.position.y > spot.y else -1.0
            return MoveAction(spot + Vec2(3.2, side * 1.3), 0.5, face=Vec2(1, 0))
        gap = {SetDepth.DEEP: 1.9, SetDepth.BALANCED: 1.3, SetDepth.SHORT: 0.7}[self.plan.depth]
        # Give ground at first, then step up and strike instead of backing into the pocket.
        gap *= clamp(1.0 - (view.time - 0.35) / 0.6, 0.0, 1.0)
        return MoveAction(self._in_front_of(view, man, gap), face=Vec2(1, 0))

    def _guess(self, habit: Habit, rusher_id: str) -> RushMove:
        odds = self.memory.expect(habit, rusher_id)
        return self.rng.choices(list(odds), [p ** 2 for p in odds.values()])[0]

    def _choose_set(self, view: PlayerView) -> PassSetAction:
        man = self.assignment.target_id or self.assignment.help_id
        if man is None:
            return PassSetAction(SetDepth.SHORT, self.rng.choice(list(RushMove)))
        guess = self._guess(Habit.RUSH_MOVE, man)
        odds = self.memory.expect(Habit.RUSH_MOVE, man)
        push = 0.02 * (self.tendency("aggression") - 50)
        weights = {
            SetDepth.DEEP: (5 * odds[RushMove.SPEED]) ** 1.5 * math.exp(-push),
            SetDepth.BALANCED: 1.2,
            SetDepth.SHORT: (2.5 * (odds[RushMove.BULL] + odds[RushMove.INSIDE])) ** 1.5
            * 0.7 * math.exp(push),
        }
        return PassSetAction(self.rng.choices(list(weights), list(weights.values()))[0], guess)

    def _in_front_of(self, view: PlayerView, rusher_id: str, gap: float) -> Vec2:
        rusher = view.agent(rusher_id)
        soon = rusher.position + rusher.velocity * 0.25
        spot = soon + (self.assignment.protect_spot - soon).unit() * gap
        # A pass blocker lets the rush come to him; crossing the line is also a penalty risk.
        return Vec2(min(spot.x, view.line - 0.9), spot.y)

    def _look_for_work(self, view: PlayerView) -> str | None:
        """An unblocked rusher coming near him, once he has had time to see him."""
        back = self.assignment.help_id is None
        found = []
        for a in view.visible_agents:
            if a.side.value != "defense":
                continue
            claimed = a.id in self.assignment.claimed
            coming = a.position.x < view.line + 0.9 if claimed else \
                a.position.x < view.line + 3.0 and a.velocity.x < -3.0
            if a.blocked or not coming or view.time < (0.9 if claimed else 0.3) \
                    or abs(a.position.y - view.me.position.y) > (6.0 if back else 2.5) \
                    or a.position.x < view.me.position.x - 1.0:
                self.spotted.pop(a.id, None)
                continue
            if a.id not in self.spotted:
                # Slower to look up when his hands are already full with a double team.
                busy = 0.3 if view.me.block else 0.0
                delay = self.rng.gauss(0.6 - 0.004 * self.ratings.awareness + busy, 0.15)
                self.spotted[a.id] = view.time + max(0.1, delay)
            seen = self.spotted[a.id]
            if view.time >= seen:
                found.append(a)
        if not found:
            return None
        # Inside out: the lineman takes the shortest way to the quarterback, the back the widest.
        middle = self.assignment.protect_spot.y
        key = lambda a: abs(a.position.y - middle)
        return (max if back else min)(found, key=key).id


class RunBlockBrain(Brain):
    """Diagram 32: hit the first man, then find the next one."""
    assignment: RunBlock

    def __init__(self, *args):
        super().__init__(*args)
        self.pulled = self.assignment.pull_to is None
        self.kicked = False
        self.leave_after = self.rng.uniform(0.3, 0.75)

    def notice_delay(self, cue: Cue, fooled: bool) -> float:
        return max(0.0, self.rng.gauss(0.10, 0.03))

    def decide(self, view: PlayerView) -> Action:
        me, job = view.me, self.assignment
        if view.noticed(CueKind.SNAP) is None:
            return MoveAction(me.position, 0.0)
        if me.block:
            if me.block.blockers > 1 and job.climb_id and me.block_target != job.climb_id:
                next_man = view.agent(job.climb_id)
                coming = (next_man.position - me.position).length < 2.5 and next_man.velocity.x < -1
                if me.block.seconds > self.leave_after or coming:
                    return ClimbAction(job.climb_id)
            return MoveAction(me.position)
        if not self.pulled:
            self.pulled = (me.position - job.pull_to).length < 1.0 or view.time > 1.7
            return MoveAction(job.pull_to)
        if job.kick_out and not self.kicked:
            end = view.agent(job.target_id)
            self.kicked = end.blocked or view.time > 1.6
            # From the inside out, however far upfield the end has come.
            soon = end.position + end.velocity * min((end.position - me.position).length / 10, 0.5)
            inside = 1.0 if me.position.y > soon.y else -1.0
            return MoveAction(Vec2(min(soon.x, view.line - 0.9), soon.y + inside * 0.5))
        man = self._next_man(view)
        if man is None:
            return MoveAction(me.position + Vec2(4, 0), 0.7)
        return MoveAction(cut_off(view, man))

    def _next_man(self, view: PlayerView) -> SeenAgent | None:
        me = view.me
        if me.block_target:
            man = view.agent(me.block_target)
            if man.position.x > me.position.x - 1.5 and not (
                    man.blocked and me.block_target == self.assignment.climb_id):
                return man
        return most_dangerous(view)


def most_dangerous(view: PlayerView) -> SeenAgent | None:
    """The unblocked man ahead who is close to him and to the ball."""
    me, ball = view.me.position, view.agent(view.carrier_id or view.passer_id).position
    free = [a for a in view.visible_agents if a.side.value == "defense" and not a.blocked
            and a.position.x > max(me.x - 1.0, ball.x - 0.5) and (a.position - me).length < 12]
    return min(free, key=lambda a: (a.position - me).length + 0.5 * (a.position - ball).length,
               default=None)


def cut_off(view: PlayerView, man: SeenAgent) -> Vec2:
    """Where to meet him so the blocker ends up between him and the ball."""
    ball = view.agent(view.carrier_id or view.passer_id).position
    gap = (man.position - view.me.position).length
    soon = man.position + man.velocity * min(gap / 9.0, 0.6)
    return soon + (ball - soon).unit() * min(0.7, gap * 0.4)
