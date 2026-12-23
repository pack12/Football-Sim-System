"""What each player thinks is true (diagram 3).

A PlayerView holds only frozen copies, never a PlayerAgent or PlayState, so a brain has
no way to reach the truth.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, replace

from .assignments import Dropback, ZoneCoverage
from .geometry import Vec2, clamp
from .players import Position
from .resolvers.movement import arrival_time
from .resolvers.passing import CATCH_HEIGHT, GRAVITY, RELEASE_HEIGHT, catch_point
from .schedule import RouteSchedule
from .state import Ball, BallStatus, CueKind, PlayerAgent, PlayState, Side
from .weapons import Hook, has, own

ASSUMED_TOP_SPEED = 10.2


@dataclass(frozen=True)
class SeenAgent:
    id: str
    side: Side
    position: Vec2
    velocity: Vec2      # may be out of date, see ViewBuilder
    role: Position
    facing: Vec2 = Vec2(1, 0)
    blocked: bool = False


@dataclass(frozen=True)
class NoticedCue:
    kind: CueKind
    source_id: str | None
    noticed_at: float
    believed: bool      # he has not seen through it


@dataclass(frozen=True)
class BlockFeel:
    """What a lineman feels through his hands."""
    leverage: float
    seconds: float              # since contact
    since_counter: float
    blockers: int
    run: bool


@dataclass(frozen=True)
class SelfView:
    """What he knows about himself."""
    position: Vec2
    velocity: Vec2
    facing: Vec2
    route_index: int
    fighting: bool
    catching: bool
    block: BlockFeel | None
    block_target: str | None
    rush_pressure: float


@dataclass(frozen=True)
class RouteKnowledge:
    """The offense's own timing, known only to the quarterback."""
    schedule: RouteSchedule
    time_behind: float
    trust: float = 0.0          # he throws it up to a man who always comes down with it


@dataclass(frozen=True)
class PlayerView:
    time: float
    line: float
    me: SelfView
    visible_agents: tuple[SeenAgent, ...]
    noticed_cues: tuple[NoticedCue, ...]
    has_ball: bool
    passer_id: str
    carrier_id: str | None
    running: bool               # the carrier is a runner, not a passer
    loose_ball: Vec2 | None     # on the ground, once he has noticed
    ball: Ball | None           # a copy, once he has noticed the throw
    ball_estimate: tuple[Vec2, float] | None    # where and in how long it comes down
    known_routes: dict[str, RouteKnowledge]
    misjudgment: dict[str, float]

    def agent(self, id: str) -> SeenAgent:
        return next(a for a in self.visible_agents if a.id == id)

    def noticed(self, kind: CueKind, source_id: str | None = None) -> NoticedCue | None:
        """The latest noticed cue of a kind."""
        return next((c for c in reversed(self.noticed_cues)
                     if c.kind is kind and source_id in (None, c.source_id)), None)

    def apparent_openness(self, receiver_id: str, spot: Vec2, flight: float) -> float:
        """Yards the nearest defender looks to be from making a play on a throw to `spot`."""
        mine = self.agent(receiver_id).side
        margins = []
        me = self.me.position
        climb = (CATCH_HEIGHT - RELEASE_HEIGHT) / flight + GRAVITY * flight / 2
        for d in self.visible_agents:
            if d.side is mine or d.blocked or d.position.x < self.line - 0.5:
                continue
            closing = d.velocity.dot((spot - d.position).unit()) / ASSUMED_TOP_SPEED
            turn_delay = 0.12 * (1 - closing)
            early = (arrival_time(d.position, d.velocity, spot, ASSUMED_TOP_SPEED)
                     + turn_delay - flight)
            # A defender beyond the spot has to come through the receiver's back.
            beyond = (d.position - spot).dot((spot - self.me.position).unit())
            margins.append(early * 8.0 + clamp(beyond, 0.0, 1.0) * 2.0)
            for part in (0.4, 0.65, 0.85):      # could he step in front of it?
                t = flight * part
                if RELEASE_HEIGHT + climb * t - GRAVITY * t * t / 2 < 3.2:
                    lane = me + (spot - me) * part
                    late = arrival_time(d.position, d.velocity, lane, ASSUMED_TOP_SPEED) + 0.25 - t
                    margins.append(late * 8.0 + 0.5)
        return min(margins, default=8.0) + self.misjudgment.get(receiver_id, 0.0)


class ViewBuilder:
    def __init__(self, rng: random.Random, schedules: dict[str, RouteSchedule]):
        self.rng = rng
        self.schedules = schedules
        self._tracking: dict[str, Vec2] = {}
        self._seen: tuple[float, dict[str, SeenAgent]] = (-1.0, {})
        self._past: list[dict[str, SeenAgent]] = []     # everybody at every step so far
        self._misjudgment: dict[str, dict[str, float]] = {}

    def build(self, agent: PlayerAgent, state: PlayState) -> PlayerView:
        now = state.time
        noticed = sorted(
            [NoticedCue(c.kind, c.source_id, agent.noticed[c.id], c.real or c.id in agent.bit_on)
             for c in state.cues if agent.noticed[c.id] <= now], key=lambda c: c.noticed_at)
        is_qb = isinstance(agent.assignment, Dropback)
        engaged = state.block_with(agent.id)
        thrown = state.ball.status is BallStatus.IN_AIR and \
            any(c.kind is CueKind.BALL_THROWN for c in noticed)
        known = {}
        if is_qb:
            known = {id: RouteKnowledge(s, state.agents[id].time_behind, own(state.agents[id].player, Hook.TRUST, 0.0))
                     for id, s in self.schedules.items()}
        return PlayerView(
            time=now, line=state.line,
            me=SelfView(agent.position, agent.velocity, agent.facing, agent.route_index,
                        state.fight_with(agent.id) is not None,
                        agent.catch is not None,
                        BlockFeel(engaged.leverage, now - engaged.started_at,
                                  now - engaged.last_counter, len(engaged.blocker_ids), engaged.run)
                        if engaged else None,
                        agent.block_target, agent.rush_pressure),
            visible_agents=self._look(agent, state),
            noticed_cues=tuple(noticed),
            has_ball=state.carrier_id == agent.id,
            passer_id=state.passer_id, carrier_id=state.carrier_id, running=state.running,
            loose_ball=state.ball.position if state.ball.status is BallStatus.LOOSE
            and any(c.kind is CueKind.FUMBLE for c in noticed) else None,
            ball=replace(state.ball) if thrown else None,
            ball_estimate=self._ball_estimate(agent, state) if thrown else None,
            known_routes=known,
            misjudgment=self._misjudge(agent) if is_qb else {},
        )

    def _copies(self, state: PlayState) -> dict[str, SeenAgent]:
        """One frozen copy of everybody per step, shared by all 22 views."""
        if self._seen[0] != state.time:
            self._seen = (state.time, {
                a.id: SeenAgent(a.id, a.side, a.position, a.velocity, a.player.position, a.facing,
                                state.block_with(a.id) is not None) for a in state.agents.values()})
            self._past.append(self._seen[1])
        return self._seen[1]

    def _look(self, viewer: PlayerAgent, state: PlayState) -> tuple[SeenAgent, ...]:
        """Until he notices a break, a defender still thinks the receiver is running the
        way he was before it. This is where separation comes from."""
        copies = self._copies(state)
        copies = self._bent(viewer, state, copies)
        stale: dict[str, Vec2] = {}
        for cue in state.cues:
            source = cue.source_id
            if (cue.kind is CueKind.ROUTE_BREAK and source not in stale
                    and viewer.noticed[cue.id] > state.time and source != state.carrier_id
                    and state.agents[source].side is not viewer.side):
                # He can see the receiver slow down, just not where he is going.
                before = cue.source_velocity
                stale[source] = before.unit() * min(before.length, copies[source].velocity.length)
        if stale:
            return tuple(replace(c, velocity=stale[id]) if id in stale else c
                         for id, c in copies.items() if id != viewer.id)
        return tuple(c for id, c in copies.items() if id != viewer.id)

    def _bent(self, viewer: PlayerAgent, state: PlayState, copies: dict[str, SeenAgent]) -> dict[str, SeenAgent]:
        """Phantom is not there for a passer. Ghost is where he was a second ago for a zone defender."""
        if isinstance(viewer.assignment, Dropback):
            hidden = [a.id for a in state.opponents(viewer) if a.player.weapon and has(a.player, Hook.UNSEEN)]
            return {id: c for id, c in copies.items() if id not in hidden} if hidden else copies
        if isinstance(viewer.assignment, ZoneCoverage) and state.ball.status is BallStatus.HELD and not state.running:
            for a in state.opponents(viewer):
                if a.player.weapon and has(a.player, Hook.SEEN_LATE):
                    steps = round(own(a.player, Hook.SEEN_LATE, 0.0) / 0.1)
                    copies = copies | {a.id: self._past[max(0, len(self._past) - 1 - steps)][a.id]}
        return copies

    def _ball_estimate(self, agent: PlayerAgent, state: PlayState) -> tuple[Vec2, float]:
        spot, eta = catch_point(state.ball)
        if agent.id not in self._tracking:
            r = agent.effective_ratings
            skill = r.skills.get("catching", 50) * 0.6 + r.awareness * 0.4
            miss = 0.9 - 0.007 * skill
            self._tracking[agent.id] = Vec2(self.rng.gauss(0, miss), self.rng.gauss(0, miss))
        # His error shrinks as the ball gets closer.
        return spot + self._tracking[agent.id] * eta, eta

    def _misjudge(self, qb: PlayerAgent) -> dict[str, float]:
        if qb.id not in self._misjudgment:
            spread = own(qb.player, Hook.DOUBT, 0.2 + 0.018 * (100 - qb.effective_ratings.awareness))
            self._misjudgment[qb.id] = {id: self.rng.gauss(0, spread) for id in self.schedules}
        return self._misjudgment[qb.id]
