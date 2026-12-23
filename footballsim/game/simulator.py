"""Plays a whole game (diagram 1)."""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from ..engine.events import Event, EventLog
from ..engine.geometry import GOAL_LINE, Vec2, clamp
from ..engine.memory import MatchupMemory
from ..engine.players import Player
from ..engine.playbook import (CONCEPTS, COVERAGES, MIDDLE, RUNS, line_up_defense, line_up_offense,
                               line_up_run)
from ..engine.resolvers.fatigue import FatigueModel
from ..engine.simulator import LineUp, PlaySimulator
from ..engine.special_teams import field_goal_units, kickoff_units, onside_units, punt_units
from ..engine.state import Side
from ..engine.weapons import Hook, has
from .coach import SNAP_TO_SNAP, CoachAI, OffensiveCall, PlayEvaluator, bucket
from .rules import KICK_TRY_SPOT, RulesEngine
from .state import GameState
from .teams import RELIEF, Team

WHISTLE = 30.0


@dataclass(frozen=True)
class PlayRecord:
    """One entry in the play-by-play."""
    before: GameState
    after: GameState
    kind: str                       # pass, run, punt, field_goal, kneel, kickoff, onside, extra_point, two_point, foul
    call: str = ""
    defense: str = ""
    log: EventLog | None = None
    names: dict[str, str] = field(default_factory=dict)     # play id -> depth chart spot
    foul: str | None = None
    foul_on: str | None = None      # play id
    accepted: bool = False
    timeout: int | None = None      # which team stopped the clock afterwards

    @property
    def line(self) -> float:
        return KICK_TRY_SPOT if self.kind == "extra_point" else self.before.ball_on


@dataclass
class Game:
    teams: tuple[Team, Team]
    plays: list[PlayRecord]
    final: GameState

    def player(self, p: PlayRecord, play_id: str) -> tuple[int, str, Player]:
        """(team, depth chart spot, who it is) for anyone in a play."""
        if p.log:
            team = p.before.offense if p.log.sides[play_id] == "offense" else p.before.defense
        else:       # a foul before the snap
            team = p.before.defense if p.foul == "offside" else p.before.offense
        spot = p.names.get(play_id, play_id)
        return team, spot, self.teams[team].roster[spot]

    def who(self, p: PlayRecord):
        """Turns play ids into names, for box_score.outcome."""
        return lambda play_id: self.player(p, play_id)[2].short_name


class PreSnapSimulator:
    """Fouls that kill the play before it starts. Audibles, motion and disguises are not built."""

    def __init__(self, rng: random.Random):
        self.rng = rng

    def run(self, offense: Team, defense: Team) -> tuple[str, str] | None:
        """(foul, who did it)"""
        jump = lambda team, id, rate: self.rng.random() < rate * (1 + 0.02 * (74 - team.roster[id].ratings.awareness))
        for id in ("LT", "LG", "C", "RG", "RT", "TE"):
            if jump(offense, id, 0.0026):
                return "false_start", id
        for id in ("RE", "NT", "DT", "LE"):
            if jump(defense, id, 0.0018):
                return "offside", id
        for kind, id, rate in (("illegal_formation", "X", 0.013), ("delay_of_game", "QB", 0.011)):
            if jump(offense, id, rate):
                return kind, id
        return None


class GameSimulator:
    def __init__(self, home: Team, away: Team, seed: int, keep_frames: bool = True, must_win: bool = False):
        self.rng = random.Random(seed)      # the only one in the game
        self.teams = (home.fresh(), away.fresh())
        self.fatigue = FatigueModel()
        # Each offense keeps its own chemistry, and habits are learned per matchup.
        self.sims = tuple(PlaySimulator(self.rng, self.fatigue) for _ in self.teams)
        self.memories = (MatchupMemory(), MatchupMemory())
        evaluator = PlayEvaluator()
        self.coaches = tuple(CoachAI(t.coach, self.rng, evaluator, t.roster["K"].ratings.skill("leg"),
                                     t.roster["K"].ratings.skill("kick_accuracy")) for t in self.teams)
        for t, coach in enumerate(self.coaches):
            coach.plan_for_weapons(self.teams[1 - t].roster)
        self.rules, self.pre_snap = RulesEngine(must_win=must_win), PreSnapSimulator(self.rng)
        self.keep_frames = keep_frames
        self.plays: list[PlayRecord] = []
        first = self.rng.choice((0, 1))
        self.state = GameState(offense=first, opening_kick=first, phase="kickoff", ball_on=35.0)
        self.done: set[int] = set()     # who has finished a possession in overtime

    def play_game(self) -> Game:
        while self.state.phase != "over":
            if self.state.phase == "coin_toss":
                kicker = self.rng.choice((0, 1))
                self.state = self.state.but(offense=kicker, phase="kickoff", ball_on=35.0)
            self.run_down()
        return Game(self.teams, self.plays, self.state)

    # --- one down ---------------------------------------------------------

    def run_down(self) -> None:
        phase = self.state.phase
        if phase == "kickoff":
            self._kickoff()
        elif phase == "try":
            self._try()
        else:
            self._scrimmage()

    def _scrimmage(self) -> None:
        s = self.state
        offense, defense = self.coaches[s.offense], self.coaches[s.defense]
        call = offense.call_offense(s)
        if s.running:       # the time between plays, now that he has chosen a tempo
            quarter = s.quarter
            self.state = s = self.rules.run_clock(s, SNAP_TO_SNAP[call.tempo] + self.rng.gauss(0, 2.0))
            if s.phase != "play" or s.quarter != quarter:
                return
            if call.kind in ("pass", "run") and s.clock < 9:
                call = offense.call_offense(s.but(running=False))
        if call.kind == "kneel":
            after = s.but(ball_on=max(1.0, s.ball_on - 1), distance=s.distance + 1, down=s.down + 1, running=True)
            if s.down == 4:
                after = s.first_down(s.defense, 100 - s.ball_on)
            self._finish(s, after, 2.0, PlayRecord(s, s, "kneel"))
            return
        theirs = defense.call_defense(s)
        if foul := self.pre_snap.run(self.teams[s.offense], self.teams[s.defense]):
            after = self.rules.dead_ball_foul(s, foul[0])
            self._finish(s, after, 0.0, PlayRecord(s, s, "foul", foul=foul[0], foul_on=foul[1], accepted=True))
            return
        if call.kind in ("punt", "field_goal"):
            log, names = self._kick(s, call.kind)
        else:
            theirs, master = self._adjust(s, call, theirs)
            log, names = self._snap(s, call, theirs)
            if master:
                log.weapon_events[master] = "Puppet Master"
                log.events.insert(0, Event(0.0, "weapon", {"player": master, "weapon": "Puppet Master"}))
            defense.their_offense.update(bucket(s), call.name)
            offense.their_defense.update(bucket(s), theirs.coverage)
        self._settle(s, self.rules.resolve(s, log), log, PlayRecord(
            s, s, call.kind, call.name, theirs.coverage if call.kind in ("pass", "run") else "", log, names))

    def _adjust(self, s: GameState, call: OffensiveCall, theirs) -> tuple[object, str | None]:
        """(the defense's call, who changed it)"""
        roster = self.teams[s.defense].roster
        master = next((id for id in ("FS", "SS", "MLB", "WLB") if has(roster[id], Hook.ADJUSTS)), None)
        if master is None:
            return theirs, None
        better = self.coaches[s.defense].adjust(s, call.name, theirs)
        return better, master if better is not theirs else None

    def _snap(self, s: GameState, call: OffensiveCall, theirs) -> tuple[EventLog, dict[str, str]]:
        line = s.ball_on
        defense = line_up_defense(COVERAGES[theirs.coverage], line, theirs.press, theirs.stunt)
        if call.kind == "run":
            offense = line_up_run(RUNS[call.name], call.side, line, {id: p for id, (p, _) in defense.items()})
        else:
            offense = line_up_offense(CONCEPTS[call.name], line, call.help_on)
        return self._simulate(s.offense, offense, self._on_field(s.offense, offense), defense,
                              self._on_field(s.defense, defense), line)

    def _on_field(self, team: int, spots) -> dict[str, str]:
        """Starters, except where a backup takes this snap. Only teams with a full roster have backups."""
        roster, out = self.teams[team].roster, {}
        for id in spots:
            second, share = RELIEF.get(id, ("", 0.0))
            out[id] = second if second in roster and self.rng.random() < share else id
        return out

    def _simulate(self, team: int, ours, our_men, theirs, their_men, line) -> tuple[EventLog, dict[str, str]]:
        """`our_men` and `their_men` say who from the depth chart fills each spot."""
        men = [LineUp(id, side, self.teams[t].condition[who[id]], job, spot)
               for side, t, spots, who in ((Side.OFFENSE, team, ours, our_men),
                                           (Side.DEFENSE, 1 - team, theirs, their_men))
               for id, (spot, job) in spots.items()]
        log = self.sims[team].simulate(men, line, self.memories[team], WHISTLE, returns=True,
                                       late=self.state.quarter in (2, 4, 5) and self.state.clock <= 120)
        self.memories[team].record(log)
        return log, {**our_men, **their_men}

    def _kick(self, s: GameState, kind: str) -> tuple[EventLog, dict[str, str]]:
        if kind == "field_goal":
            ours, theirs = field_goal_units(s.ball_on)
        else:
            # Pin them deep when he can, otherwise as far as he can hit it.
            deep = min(s.ball_on + 49, 92.0)
            ours, theirs = punt_units(s.ball_on, Vec2(deep, MIDDLE + self.rng.choice((-9, 9))))
        kicking, returning = self.teams[s.offense].kicking_unit(kind), self.teams[s.defense].return_unit(kind)
        return self._simulate(s.offense, ours, kicking, theirs, returning, s.ball_on)

    def _kickoff(self) -> None:
        s = self.state
        kind = "onside" if self.coaches[s.offense].onside(s) else "kickoff"
        ours, theirs = onside_units(self.rng.choice((1.0, -1.0))) if kind == "onside" else \
            kickoff_units(Vec2(clamp(self.rng.gauss(96, 4), 84, 106), MIDDLE + self.rng.uniform(-14, 14)))
        log, names = self._simulate(s.offense, ours, self.teams[s.offense].kicking_unit("kickoff"),
                                    theirs, self.teams[s.defense].return_unit("kickoff"), 35.0)
        self._settle(s, self.rules.resolve_kickoff(s, log), log, PlayRecord(s, s, kind, log=log, names=names))

    def _try(self) -> None:
        s = self.state
        if s.quarter >= 4 and s.clock <= 0 and s.lead > 0:
            self.state = s.but(phase="over")        # the game is already won
            return
        if self.coaches[s.offense].go_for_two(s):
            call = self.coaches[s.offense]._pick_play(s, "normal")
            log, names = self._snap(s, call, self.coaches[s.defense].call_defense(s))
            after, record = self.rules.resolve_try(s, log, 2), PlayRecord(s, s, "two_point", call.name, "", log, names)
        else:
            log, names = self._kick(s.but(ball_on=KICK_TRY_SPOT), "field_goal")
            after, record = self.rules.resolve_try(s, log, 1), PlayRecord(s, s, "extra_point", log=log, names=names)
        self._finish(s, after, 0.0, record)
        if self.state.clock <= 0 and self.state.phase != "over":
            self.state = self.rules.next_quarter(self.state)

    # --- after the whistle ------------------------------------------------

    def _settle(self, before: GameState, played: GameState, log: EventLog, record: PlayRecord) -> None:
        """Penalties, then the clock."""
        foul, instead, team = self.rules.options(before, log, played)
        after, accepted = played, False
        if foul:
            accepted = team == -1 or self.coaches[team].choose_penalty(instead, played, team)
            after = instead if accepted else played
        seconds = log.end_time
        if record.kind in ("kickoff", "onside"):    # the clock starts when it is touched
            first = next((e.time for e in log.events if e.kind in ("kick_caught", "recovered")), log.end_time)
            seconds = log.end_time - first
        self._finish(before, after, seconds, PlayRecord(
            record.before, record.after, record.kind, record.call, record.defense, log, record.names,
            foul.kind if foul else None, foul.player_id if foul else None, accepted), log.end_time)

    def _finish(self, before: GameState, after: GameState, seconds: float, record: PlayRecord,
                rest: float = 0.0) -> None:
        timed = self.rules.run_clock(after, seconds) if seconds else after
        stopped_by = None
        for team in (before.defense, before.offense):
            if timed.phase == "play" and timed.running and self.coaches[team].use_timeout(timed, team):
                left = list(timed.timeouts)
                left[team] -= 1
                timed, stopped_by = timed.but(timeouts=tuple(left), running=False), team
                break
        if before.quarter == 5:
            if before.phase == "play" and (timed.offense != before.offense or timed.phase != "play"):
                self.done.add(before.offense)
            elif before.phase == "kickoff" and (timed.offense == before.offense or timed.phase != "play"):
                self.done.add(before.defense)       # he scored on it, or lost it
            if self.rules.overtime_over(timed, self.done):
                timed = timed.but(phase="over")
        self.state = timed
        if record.log and not self.keep_frames:
            record.log.frames = record.log.frames[-1:]
        self.plays.append(PlayRecord(
            record.before, timed, record.kind, record.call, record.defense, record.log, record.names,
            record.foul, record.foul_on, record.accepted, stopped_by))
        # Standing between plays is not much of a rest. Halftime is.
        pause = 25.0 if timed.phase != before.phase or timed.offense != before.offense else 9.0
        if timed.quarter == 3 and before.quarter == 2:
            pause = 400.0
        for t in self.teams:
            for c in t.condition.values():
                self.fatigue.recover(c, pause)
