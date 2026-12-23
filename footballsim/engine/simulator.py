"""Runs one play from snap to whistle in 0.1 s steps (diagram 2)."""
from __future__ import annotations

import random
from dataclasses import dataclass

from .actions import (Action, CatchAction, ClimbAction, EvadeAction, FakeHandoffAction,
                      FairCatchAction, HandoffAction, KickAction, KickKind, MoveAction, PassSetAction,
                      PressAction, ReleaseAction, RushMoveAction, ScrambleAction, StayInAction, TackleAction,
                      ThrowAction, ThrowAwayAction)
from .assignments import (CHECKS_FIRST, LOOK, Assignment, Block, CoverLane, Dropback, Handoff, Kick, PassRush, Pursuit,
                          ReturnWall, Route, RunBlock, ZoneCoverage)
from .brains import CarrierBrain, carrier_brain, make_brain
from .events import EventLog, Frame
from .geometry import FIELD_WIDTH, GOAL_LINE, clamp, Vec2, in_bounds, turned_around
from .memory import MatchupMemory
from .players import PlayerCondition
from .resolvers.blocking import BlockModel, LineChemistry
from .resolvers.fatigue import FatigueModel
from .resolvers.fouls import FoulModel
from .resolvers.kicking import KickModel
from .resolvers.loose_ball import LooseBallModel
from .resolvers.movement import MovementModel
from .resolvers.passing import GRAVITY, RELEASE_HEIGHT, PassModel, fly
from .resolvers.press import PressModel
from .resolvers.run_blocking import RunBlockModel
from .resolvers.tackling import TackleModel
from .schedule import RouteSchedule, is_break, reached
from .state import Ball, BallStatus, Cue, CueKind, PlayerAgent, PlayState, Side
from .view import ViewBuilder
from .weapons import Hook, has, note

THROWN_AWAY_PACE = 24.0     # yards per second

BREAK_NAMES = {True: "route_break", False: "fake_break"}


@dataclass(frozen=True)
class LineUp:
    """One player's spot and job at the snap."""
    id: str
    side: Side
    condition: PlayerCondition
    assignment: Assignment
    position: Vec2


class PlaySimulator:
    DT = 0.1

    def __init__(self, rng: random.Random, fatigue: FatigueModel | None = None,
                 chemistry: LineChemistry | None = None):
        self.rng = rng
        self.fatigue = fatigue or FatigueModel()
        self.kicking = KickModel(rng)
        fouls = FoulModel(rng)
        self.passing = PassModel(rng, fouls)
        blocking = BlockModel(rng, fouls, chemistry or LineChemistry())
        self.resolvers = [PressModel(rng, fouls), MovementModel(), blocking,
                          RunBlockModel(rng, fouls), TackleModel(rng, blocking), LooseBallModel(rng),
                          self.passing, self.kicking, self.fatigue]

    def simulate(self, players: list[LineUp], line: float, memory: MatchupMemory,
                 whistle: float = 15.0, stop_at_catch: bool = False,
                 returns: bool = False, late: bool = False) -> EventLog:
        """`whistle` ends the play at a set time, for drills where nobody throws. With `returns`, a
        side that takes the ball away can run it back."""
        agents = {p.id: self._agent(p) for p in players}
        state = PlayState(agents, Ball(Vec2(line, 0), 1.2), line,
                          EventLog({p.id: p.side.value for p in players}),
                          stop_at_catch=stop_at_catch, returns=returns, late=late)
        self.memory = memory
        self.is_run = any(isinstance(p.assignment, Handoff) for p in players)
        self.brains = {a.id: self._brain(a) for a in agents.values()}
        self.schedules = {
            a.id: RouteSchedule(a.assignment, a.position, a.effective_ratings,
                                LOOK if a.assignment.name in CHECKS_FIRST else 0.1)
            for a in agents.values() if isinstance(a.assignment, Route)}
        self.views = ViewBuilder(self.rng, self.schedules)
        passer = next(a for a in agents.values() if isinstance(a.assignment, (Dropback, Handoff, Kick)))
        state.carrier_id = state.passer_id = passer.id
        state.ball.position = passer.position
        self._add_cue(state, CueKind.SNAP)
        self._record_frame(state)
        while not state.is_dead:
            self._step(state)
            if state.time >= whistle and not state.is_dead:
                state.end("whistle")
        if state.log.end_reason == "throw_away":
            self._show_it_go(state)
        return state.log

    def _show_it_go(self, state: PlayState) -> None:
        """The film of a ball thrown away, over the nearest sideline. The play is already over and nothing here is
        random, so it cannot change what came of it, or any play after it."""
        qb, ball = state.agents[state.passer_id], state.ball
        me, left = qb.position, qb.position.y >= FIELD_WIDTH / 2
        # Past the line and toward somebody on that side, as a quarterback has to.
        near = max((a for a in state.agents.values() if a.id in self.schedules),
                   key=lambda a: a.position.y if left else -a.position.y, default=qb)
        spot = Vec2(min(max(state.line + 2, near.position.x), me.x + 25), FIELD_WIDTH + 1 if left else -1.0)
        flight = (spot - me).length / THROWN_AWAY_PACE
        ball.position, ball.height, ball.velocity = me, RELEASE_HEIGHT, (spot - me) * (1 / flight)
        ball.climb = GRAVITY * flight / 2 - RELEASE_HEIGHT / flight
        while ball.height > 0.05:
            ball.position, ball.height = fly(ball, self.DT)
            ball.climb -= GRAVITY * self.DT
            for a in state.agents.values():         # everybody pulls up
                a.velocity = a.velocity * 0.75
                a.position = a.position + a.velocity * self.DT
            state.time = round(state.time + self.DT, 3)
            self._record_frame(state)

    def _brain(self, a: PlayerAgent):
        brain = make_brain(a.assignment, a.id, a.effective_ratings, a.player.tendencies, self.rng, self.memory)
        brain.arm(a.player, self.is_run)
        return brain

    def _agent(self, p: LineUp) -> PlayerAgent:
        player = p.condition.player
        facing = Vec2(1 if p.side is Side.OFFENSE else -1, 0)
        ratings = self.fatigue.effective(player.ratings, p.condition, player.morale)
        agent = PlayerAgent(p.id, p.side, player, p.condition, p.assignment, ratings,
                            p.position, facing)
        if isinstance(p.assignment, (Block, RunBlock)):
            agent.block_target = p.assignment.target_id
        return agent

    def _step(self, state: PlayState) -> None:
        # Everyone decides from the same moment, so nobody reacts to a choice made this step.
        views = {a.id: self.views.build(a, state) for a in state.agents.values()}
        actions = {id: self.brains[id].act(view) for id, view in views.items()}
        for id, action in actions.items():
            self._apply(action, state.agents[id], state)
        for resolver in self.resolvers:
            if not state.is_dead:
                resolver.resolve(state, self.DT)
        if state.ball.status is BallStatus.LOOSE and not any(c.kind is CueKind.FUMBLE for c in state.cues):
            self._add_cue(state, CueKind.FUMBLE)
        if state.log.first("kick_landed") and not any(c.kind is CueKind.KICK_DOWN for c in state.cues):
            self._add_cue(state, CueKind.KICK_DOWN)
        if state.taken_by and not state.is_dead:
            self._turn_around(state)
        if state.running and not state.is_dead:
            self._follow_runner(state)
        if state.carrier_id and not state.is_dead:
            state.ball.position = state.agents[state.carrier_id].position
        state.time = round(state.time + self.DT, 3)
        if not state.is_dead:
            self._advance_routes(state)
        self._record_frame(state)

    def _apply(self, action: Action, agent: PlayerAgent, state: PlayState) -> None:
        match action:
            case MoveAction():
                agent.move = action
            case ReleaseAction():
                agent.release = action.move
            case PressAction():
                agent.press = action
            case PassSetAction():
                agent.pass_set = action
            case RushMoveAction():
                if block := state.block_with(agent.id):
                    block.counter = action.move
                else:
                    agent.rush_move = action.move
            case ClimbAction():
                block = state.block_with(agent.id)
                # A Black Hole takes both of them, unless the run is going well away from him.
                him = state.agents[block.rusher_id] if block else None
                held = him and has(him.player, Hook.DOUBLE_HELP) and not (
                    isinstance(agent.assignment, RunBlock) and abs(agent.assignment.aim.y - him.position.y) > 3.7)
                if block and len(block.blocker_ids) > 1 and not held:   # never abandon a man one-on-one
                    block.blocker_ids.remove(agent.id)
                    agent.block_target = action.next_defender
                    state.log.add(state.time, "climb" if block.run else "pickup", blocker=agent.id, rusher=action.next_defender)
            case TackleAction():
                him = state.agents[action.carrier_id]
                agent.tackle = action
                agent.move = MoveAction(him.position + him.velocity * 0.15,
                                        0.8 if action.controlled else 1.0)
            case EvadeAction():
                agent.evade, agent.evade_until = action.kind, state.time + 0.5
            case HandoffAction() if state.carrier_id == agent.id:
                back = state.agents[action.to_player]
                state.carrier_id = back.id
                state.log.add(state.time, "handoff", player=back.id)
                self._add_cue(state, CueKind.HANDOFF, back)
            case FakeHandoffAction() if state.carrier_id == agent.id:
                state.log.add(state.time, "fake_handoff", player=action.to_player)
                self._add_cue(state, CueKind.HANDOFF, state.agents[action.to_player], real=False)
            case ScrambleAction() if state.carrier_id == agent.id:
                state.scrambling = True
                state.log.add(state.time, "scramble", player=agent.id)
                self._add_cue(state, CueKind.SCRAMBLE, agent)
            case CatchAction():
                agent.catch = action
            case ThrowAction() if state.carrier_id == agent.id:
                target = state.agents[action.receiver_id]
                rival = min((o.position - target.position).length for o in state.opponents(target))
                state.log.add(state.time, "throw", target=target.id, arc=action.arc.value,
                              x=action.target_point.x, y=action.target_point.y,
                              separation=round(rival, 2),
                              time_behind=round(target.time_behind, 2))
                self.passing.launch(action, agent, state)
                self._note_throw(state, agent, target)
                self._add_cue(state, CueKind.BALL_THROWN, agent)
            case StayInAction() if isinstance(agent.assignment, Route) and state.ball.status is BallStatus.HELD:
                qb = state.agents[state.passer_id]
                agent.assignment = Block(action.rusher_id, None, qb.assignment.spot, frozenset())
                agent.block_target = action.rusher_id
                self.brains[agent.id] = self._brain(agent)
                if schedule := self.schedules.get(agent.id):
                    schedule.ready = 99.0       # the quarterback sees him stay in and stops waiting for him
                state.log.add(state.time, "stays_in", player=agent.id, rusher=action.rusher_id)
            case KickAction() if state.carrier_id == agent.id:
                state.log.add(state.time, "kick", player=agent.id, type=action.kind.value, x=agent.position.x)
                self.kicking.launch(action.kind, action.target, agent, state)
                self._add_cue(state, CueKind.BALL_THROWN, agent)
                self._after_kick(state, action.kind)
            case FairCatchAction():
                agent.fair_catch = True
                state.log.add(state.time, "fair_catch_signal", player=agent.id)
            case ThrowAwayAction() if state.carrier_id == agent.id:
                state.log.add(state.time, "throw_away")
                state.end("throw_away")

    @staticmethod
    def _note_throw(state: PlayState, qb: PlayerAgent, target: PlayerAgent) -> None:
        """Some Weapons only change what people see. A throw is when that shows."""
        if has(qb.player, Hook.DOUBT):
            note(state, qb)
        near = min(state.opponents(target), key=lambda o: (o.position - target.position).length)
        if has(target.player, Hook.SEEN_LATE) and isinstance(near.assignment, ZoneCoverage):
            note(state, target)
        if has(near.player, Hook.UNSEEN) or has(near.player, Hook.BREAK_DELAY):
            note(state, near)

    def _after_kick(self, state: PlayState, kind: KickKind) -> None:
        """The blockers on a punt run down under it, and the rushers turn to block."""
        if kind is not KickKind.PUNT or state.ball.kick is None:
            return
        for a in state.agents.values():
            if isinstance(a.assignment, Block):
                a.assignment = CoverLane(clamp(a.position.y + 2.2 * (a.position.y - FIELD_WIDTH / 2), 4, FIELD_WIDTH - 4))
            elif isinstance(a.assignment, PassRush):
                a.assignment = ReturnWall(a.position.y)
            else:
                continue
            a.block_target = None
            self.brains[a.id] = self._brain(a)

    def _turn_around(self, state: PlayState) -> None:
        """The ball changed hands and is going the other way.

        Every brain and resolver has the offense going toward +x. So the field is turned around and
        the sides trade places, and running, blocking and tackling work as they always do. The log
        keeps the first offense's direction, see EventLog.add."""
        runner_id, how = state.taken_by
        state.taken_by = None
        state.log.turned = not state.log.turned
        state.returning = True
        ball = state.ball
        ball.position, ball.velocity, ball.kick = turned_around(ball.position), Vec2(), None
        for a in state.agents.values():
            a.side = Side.DEFENSE if a.side is Side.OFFENSE else Side.OFFENSE
            a.position = turned_around(a.position)
            a.velocity, a.facing = a.velocity * -1, a.facing * -1
            a.move = a.catch = a.tackle = a.evade = a.press = a.pass_set = a.rush_move = None
            a.beaten, a.block_target, a.rush_pressure = (), None, 0.0
            a.assignment = Pursuit()
        state.blocks, state.hand_fights, state.tackle = [], [], None
        # There is no line any more, and the runner is not a passer.
        state.line, state.passer_id, state.scrambling = -30.0, runner_id, True
        free = [a for a in state.agents.values() if a.side is Side.DEFENSE]
        runner = state.agents[runner_id]
        mates = [a for a in state.agents.values() if a.side is Side.OFFENSE and a is not runner]
        for a in sorted(mates, key=lambda a: min((d.position - a.position).length for d in free)):
            ahead = [d for d in free if d.position.x > a.position.x - 1.5]
            man = min(ahead, key=lambda d: (d.position - a.position).length, default=None)
            if man:
                free.remove(man)
            a.assignment = RunBlock(man.id if man else None, runner.position)
            a.block_target = man.id if man else None
        runner.assignment = RunBlock(None, runner.position)
        self.schedules, self.views = {}, ViewBuilder(self.rng, {})
        self.brains = {a.id: self._brain(a) for a in state.agents.values()}
        self.brains[runner_id] = carrier_brain(self.brains[runner_id])
        self._add_cue(state, CueKind.CAUGHT, runner)
        state.log.add(state.time, "return", player=runner_id, how=how, x=runner.position.x)
        if runner.position.x < -1.0:        # deep in his own end zone he takes a knee
            state.end("touchback")

    def _follow_runner(self, state: PlayState) -> None:
        """Hand a new ball carrier over to CarrierBrain, and see whether he is still in play."""
        runner = state.agents[state.carrier_id]
        if not isinstance(self.brains[runner.id], CarrierBrain):
            self.brains[runner.id] = carrier_brain(self.brains[runner.id])
            if not any(c.kind in (CueKind.SCRAMBLE, CueKind.HANDOFF) and c.real for c in state.cues):
                self._add_cue(state, CueKind.CAUGHT, runner)
        if runner.position.x >= GOAL_LINE:
            state.log.add(state.time, "touchdown", player=runner.id, x=GOAL_LINE)
            state.end("touchdown")
        elif not in_bounds(runner.position):
            x = max(runner.position.x, -1.0)
            state.log.add(state.time, "ran_out", player=runner.id, x=x)
            state.end("sack" if runner.id == state.passer_id and x < state.line else "ran_out")

    def _advance_routes(self, state: PlayState) -> None:
        thrown = next((c for c in state.cues if c.kind is CueKind.BALL_THROWN), None)
        for id, schedule in self.schedules.items():
            agent = state.agents[id]
            if not isinstance(agent.assignment, Route):     # a back who stayed in
                continue
            agent.time_behind = schedule.time_behind(agent.position, state.time, agent.time_behind)
            if thrown and (agent.noticed[thrown.id] <= state.time or state.running):
                continue    # he has left the route to play the ball
            route, i = agent.assignment, agent.route_index
            if reached(route, i, agent.position):
                agent.route_index += 1
                if is_break(route, i):
                    self._add_cue(state, CueKind.ROUTE_BREAK, agent, not route.points[i].is_fake)

    def _add_cue(self, state: PlayState, kind: CueKind, source: PlayerAgent | None = None,
                 real: bool = True) -> None:
        cue = Cue(len(state.cues), kind, state.time, source.id if source else None,
                  source.velocity if source else Vec2(), real)
        state.cues.append(cue)
        for agent in state.agents.values():
            brain = self.brains[agent.id]
            fooled = kind is CueKind.ROUTE_BREAK and any(
                c.id in agent.bit_on and c.source_id == cue.source_id for c in state.cues)
            agent.noticed[cue.id] = state.time + brain.notice_delay(cue, fooled)
            if kind is CueKind.HANDOFF and agent.side is Side.DEFENSE and has(agent.player, Hook.READS_MINDS):
                note(state, agent)
            if not real and source and agent.side is not source.side and brain.believes_cue(cue):
                agent.bit_on.add(cue.id)
                state.log.add(state.time, "bit_on_fake", player=agent.id)
        if kind is CueKind.ROUTE_BREAK:
            state.log.add(state.time, BREAK_NAMES[real], player=source.id)

    @staticmethod
    def _record_frame(state: PlayState) -> None:
        b = state.ball
        real = turned_around if state.log.turned else lambda p: p
        where = {a.id: real(a.position) for a in state.agents.values()}
        at = real(b.position)
        height = b.height if b.status is not BallStatus.HELD else 1.2
        state.log.frames.append(Frame(
            state.time,
            {id: (round(p.x, 2), round(p.y, 2)) for id, p in where.items()},
            (round(at.x, 2), round(at.y, 2), round(max(0.0, height), 2))))
