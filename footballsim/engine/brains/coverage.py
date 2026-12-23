"""Man and zone defenders."""
from __future__ import annotations

from ..actions import Action, CatchAction, CatchStyle, MoveAction, PressAction, PressTechnique
from ..assignments import ManCoverage, ZoneCoverage
from ..geometry import BACK_LINE, Vec2, clamp
from ..memory import Habit
from ..players import Position
from ..resolvers.movement import arrival_time, top_speed
from ..resolvers.passing import fly
from ..state import Cue, CueKind
from ..view import PlayerView, SeenAgent
from ..weapons import Hook
from .defender import DefenderBrain


# Multiply how long a defender takes to see a break or a throw. In zone he faces the quarterback and
# sees it all coming; in man his eyes are on one receiver, who is trying to fool him.
EYES, MAN_EYES = 0.5, 0.9


class ManCoverageBrain(DefenderBrain):
    """Stays between the receiver and the end zone, and drives on breaks he has noticed."""
    assignment: ManCoverage
    CUSHION_TO_TURN = 3.0

    def __init__(self, *args):
        super().__init__(*args)
        self.technique: PressTechnique | None = None

    def notice_delay(self, cue: Cue, fooled: bool) -> float:
        r = self.ratings
        if cue.kind is CueKind.ROUTE_BREAK:
            eyes = 0.65 * r.skill("man_coverage") + 0.35 * r.awareness
            delay = 0.62 - 0.0046 * eyes - 0.0006 * (self.tendency("gamble") - 50)
            return max(0.04, self.bend(Hook.BREAK_DELAY, self.rng.gauss(delay * MAN_EYES, 0.04))) + (0.3 if fooled else 0.0)
        if cue.kind is CueKind.BALL_THROWN:
            # His eyes are on the receiver, so he often learns from the receiver's reaction.
            return max(0.1, self.rng.gauss(0.62 - 0.004 * r.awareness, 0.12))
        # Pass first: he makes sure it is a run before leaving his man.
        return super().notice_delay(cue, fooled) + (0.1 if cue.kind is CueKind.HANDOFF else 0.0)

    def believes_cue(self, cue: Cue) -> bool:
        if cue.real:
            return True
        if cue.kind is CueKind.HANDOFF:
            return self._bites_on_run(0.12)
        if self.bend(Hook.NEVER_FOOLED, 0.0):
            return False
        chance = 0.4 + 0.005 * (self.tendency("gamble") - 50) - 0.006 * (self.ratings.awareness - 70)
        return self.rng.random() < clamp(chance, 0.05, 0.95)

    def decide(self, view: PlayerView) -> Action:
        me = view.me
        if view.noticed(CueKind.SNAP) is None:
            if self.assignment.press and self.technique is None:
                return self._choose_press()
            return MoveAction(me.position, 0.0, face=Vec2(-1, 0))
        return self.react(view) or self._cover(view)

    def _choose_press(self) -> PressAction:
        r = self.ratings
        jam = 0.4 + 0.01 * (r.skill("press") - 70) + 0.005 * (r.strength - 60)
        self.technique = self.rng.choices(
            list(PressTechnique), [max(0.1, jam), 0.4, 0.2])[0]     # JAM, MIRROR, BAIL
        guess = None
        if self.technique is PressTechnique.MIRROR:
            odds = self.memory.expect(Habit.RELEASE, self.assignment.receiver_id)
            # Squared, so he leans on a habit once he has seen it.
            guess = self.rng.choices(list(odds), [p ** 2 for p in odds.values()])[0]
        return PressAction(self.technique, guess)

    def _cover(self, view: PlayerView) -> MoveAction:
        me, job = view.me, self.assignment
        him = view.agent(job.receiver_id)
        depth = me.position.x - him.position.x
        if him.position.x < view.line - 1.0:
            # A back who may be staying in to block: wait for him, do not chase him.
            return MoveAction(Vec2(max(view.line + 3.5, me.position.x - 1), him.position.y), 0.6,
                              face=Vec2(-1, 0))
        if self.technique in (PressTechnique.JAM, PressTechnique.MIRROR) \
                and him.position.x < view.line + 0.8:
            return MoveAction(Vec2(view.line + 1.2, him.position.y), 0.6, face=Vec2(-1, 0))

        cue = view.noticed(CueKind.ROUTE_BREAK, him.id)
        speed = him.velocity.length
        vertical = speed > 1.0 and him.velocity.x > 0.7 * speed
        if cue and cue.believed and not vertical:
            # Drive: aim where he will be by the time I can get there.
            gap = (him.position - me.position).length
            ahead = clamp(gap / 9.0, 0.15, 0.7)
            return MoveAction(him.position + him.velocity * ahead)
        if depth > self.CUSHION_TO_TURN and self.technique is not PressTechnique.BAIL:
            goal = him.position + him.velocity * 0.5 + Vec2(4.0, job.inside * 0.5)
            return MoveAction(goal, face=Vec2(-1, 0))
        # Running with him: stay a step on top, slightly inside.
        # He matches the receiver's speed, so a receiver who brakes early gives the break away.
        on_top = 3.0 if self.technique is PressTechnique.BAIL else 1.0
        if cue and not cue.believed:
            on_top = 3.0        # he smells a double move, so nothing gets over his head
        error = him.position + Vec2(on_top, job.inside * 0.6) - me.position
        pace = him.velocity + error * 1.5
        return MoveAction(me.position + pace * 0.5,
                          min(1.0, pace.length / top_speed(self.ratings)))


class ZoneCoverageBrain(DefenderBrain):
    """Diagram 15: drop, scan, carry a receiver who enters, let him go at the edge."""
    assignment: ZoneCoverage
    LEASH = 11.0        # how far from his spot he will go with a man
    TOP = 2.8           # yards a deep man stays over the top
    SHORT = 4.0         # anything shorter is thrown in front of him
    CHEAT = 5.0         # how far he comes up for it before the throw
    JUMP = 5.0          # how far outside his zone he will go to break on a throw he sees coming
    JUMP_AT = 1.3

    def notice_delay(self, cue: Cue, fooled: bool) -> float:
        r = self.ratings
        eyes = 0.65 * r.skill("zone_coverage") + 0.35 * r.awareness
        if cue.kind is CueKind.BALL_THROWN:     # he is watching the quarterback
            return max(0.08, self.rng.gauss((0.42 - 0.0032 * eyes) * EYES, 0.05))
        if cue.kind is CueKind.ROUTE_BREAK:
            return max(0.1, self.rng.gauss((0.62 - 0.0042 * eyes) * EYES, 0.05))
        wait = 0.22 if self.assignment.deep else 0.05
        return super().notice_delay(cue, fooled) + (wait if cue.kind is CueKind.HANDOFF else 0.0)

    def believes_cue(self, cue: Cue) -> bool:
        if cue.kind is CueKind.HANDOFF and not cue.real:
            return self._bites_on_run(0.1 if self.assignment.deep else 0.5)
        return cue.real or self.rng.random() < 0.3 + 0.005 * (self.tendency("gamble") - 50)

    def decide(self, view: PlayerView) -> Action:
        if view.noticed(CueKind.SNAP) is None:
            return MoveAction(view.me.position, 0.0, face=Vec2(-1, 0))
        return self.react(view) or (self._deep(view) if self.assignment.deep else self._under(view))

    def _play_ball(self, view: PlayerView) -> Action:
        """Step in front of the throw if he can get to its path, otherwise go to the spot."""
        me, (spot, eta) = view.me, view.ball_estimate
        top = top_speed(self.ratings)
        t = 0.1
        while t < eta - 0.05 and not me.catching:
            place, height = fly(view.ball, t)
            if height < 3.1 and arrival_time(me.position, me.velocity, place, top) <= t + 0.05:
                if t <= 0.25:
                    miss = (place - (me.position + me.velocity * t)).length
                    if miss < 1.2:
                        return CatchAction(CatchStyle.HIGH_POINT if height > 2.3 else CatchStyle.HANDS)
                return MoveAction(place)
            t += 0.1
        return super()._play_ball(view)

    def _threats(self, view: PlayerView) -> list[SeenAgent]:
        z = self.assignment
        slack = 2.5 if z.deep else 1.0
        found = []
        for a in view.visible_agents:
            if a.id not in z.receivers:
                continue
            soon = a.position + a.velocity * 0.5
            shallow, limit = (view.line + 7, 999) if z.deep else (view.line + 0.5, z.landmark.x + 6)
            if abs(soon.y - z.landmark.y) < z.half_width + slack and shallow < soon.x < limit:
                found.append(a)
        return found

    def _deep(self, view: PlayerView) -> MoveAction:
        z, me = self.assignment, view.me.position
        threats = self._threats(view)
        # No need to be far deeper than the deepest man on his side of the field.
        near = [a.position.x + a.velocity.x * 0.5 for a in view.visible_agents
                if a.id in z.receivers and abs(a.position.y - z.landmark.y) < z.half_width + 6]
        floor = min(z.landmark.x, BACK_LINE - 3, max([view.line + 9, *(x + 6 for x in near)]))
        if not threats:
            return MoveAction(Vec2(floor, z.landmark.y), 0.8, face=Vec2(-1, 0))
        deepest = max(threats, key=lambda a: a.position.x + a.velocity.x * 0.5)
        soon = deepest.position + deepest.velocity * 0.5
        # Two men in his area: split them. One: lean on him.
        middle = sum((a.position + a.velocity * 0.5).y for a in threats) / len(threats)
        side = clamp(middle, z.landmark.y - z.half_width, z.landmark.y + z.half_width)
        cushion = self.TOP - 1 if soon.x > view.line + 14 else self.TOP
        # A receiver who throttles down is about to turn around, so the cushion can go.
        if view.time > 1.0:
            cushion *= clamp(deepest.velocity.x / 7.0, 0.1, 1.0)
        goal = Vec2(min(BACK_LINE - 2, max(soon.x + cushion, min(floor, me.x))), side)
        easy = deepest.velocity.x < 6 and goal.x - me.x < 3
        return MoveAction(goal, face=Vec2(-1, 0) if easy else None)

    def _stared_at(self, view: PlayerView, qb: SeenAgent) -> SeenAgent | None:
        """The receiver nearest to where the quarterback is facing, if one is close to that line and
        this defender is the closest man to him."""
        me = view.me.position
        def off(a: SeenAgent) -> float:
            gap = a.position + a.velocity * 0.5 - qb.position
            return abs(gap.x * qb.facing.y - gap.y * qb.facing.x) if gap.dot(qb.facing) > 0 else 99.0
        man = min((a for a in view.visible_agents if a.id in self.assignment.receivers), key=off, default=None)
        if man is None or off(man) > 2.5:
            return None
        mine = (man.position - me).length
        closer = any(a.side.value == "defense" and a.role is not Position.DL and (a.position - man.position).length < mine - 0.3
                     for a in view.visible_agents)
        return None if closer else man

    def _under(self, view: PlayerView) -> MoveAction:
        z, me = self.assignment, view.me.position
        qb = view.agent(view.passer_id)
        # The quarterback's eyes pull him toward the throw he expects.
        lean = 0.0
        if qb.facing.x > 0.3:
            looking_at = qb.position.y + qb.facing.y / qb.facing.x * (z.landmark.x - qb.position.x)
            lean = 0.35 * clamp(looking_at - z.landmark.y, -5, 5)
            if view.time > self.JUMP_AT and (target := self._stared_at(view, qb)):
                # He breaks on the man the quarterback is looking at, before the throw.
                spot = target.position + target.velocity * 0.5
                if (spot - z.landmark).length < z.half_width + self.JUMP:
                    return MoveAction(spot + Vec2(1.0, 0))
        home = z.landmark + Vec2(0, lean)
        threats = self._threats(view)
        if threats:
            # High to low: the deeper route first. A short one is thrown in front of him, and he
            # comes up once it is.
            soon = {a.id: a.position + a.velocity * 0.45 for a in threats}
            deeper = [a for a in threats if soon[a.id].x > view.line + self.SHORT]
            man = min(deeper or threats, key=lambda a: (a.position - me).length)
            there = soon[man.id]
            if not deeper:
                there = Vec2(max(there.x + 2.5, z.landmark.x - self.CHEAT), there.y)
            goal = z.landmark + (there - z.landmark).limited(self.LEASH)
            return MoveAction(goal, face=None if (goal - me).length > 2 else Vec2(-1, 0))
        return MoveAction(home, 0.9, face=None if (home - me).length > 3 else Vec2(-1, 0))
