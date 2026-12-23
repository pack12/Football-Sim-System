"""Turns the EventLog of a play into the next GameState (design rule 3). Reads nothing else."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..engine.events import EventLog, Foul
from ..engine.geometry import GOAL_LINE
from ..engine.special_teams import KICKOFF_FROM
from .state import BAD_KICKOFF, KICKOFF_TOUCHBACK, OVERTIME, QUARTER, TOUCHBACK, GameState

TRY_SPOT = GOAL_LINE - 2.0          # going for two
KICK_TRY_SPOT = GOAL_LINE - 15.0


@dataclass(frozen=True)
class Penalty:
    yards: float
    first_down: bool = False        # automatic, against the defense
    spot: bool = False              # from where it happened, not from the line
    adds_on: bool = False           # on top of the play, when the play itself counted


@dataclass(frozen=True)
class Ruleset:
    """What a league could change."""
    penalties: dict[str, Penalty] = field(default_factory=lambda: {
        "holding": Penalty(10),
        "false_start": Penalty(5),
        "offside": Penalty(5),
        "illegal_contact": Penalty(5, first_down=True),
        "pass_interference": Penalty(0, first_down=True, spot=True),
        "face_mask": Penalty(15, first_down=True, adds_on=True),
        "roughing_passer": Penalty(15, first_down=True, adds_on=True),
        "unnecessary_roughness": Penalty(15, first_down=True, adds_on=True),
        "offensive_interference": Penalty(10),
        "illegal_formation": Penalty(5),
        "delay_of_game": Penalty(5),
    })
    touchback: float = TOUCHBACK
    kickoff_touchback: float = KICKOFF_TOUCHBACK
    bad_kickoff: float = BAD_KICKOFF
    # Outside these last seconds of each half, going out of bounds only stops the clock briefly.
    out_of_bounds_stops: tuple[float, float] = (120.0, 300.0)


@dataclass(frozen=True)
class Ending:
    """Where the ball finished and who has it, in the first offense's direction."""
    spot: float
    changed: bool           # the other team ended up with it
    ever_changed: bool
    reason: str


def read_ending(log: EventLog) -> Ending:
    changed = len(log.possession_changes) % 2 == 1
    last = log.events[-1] if log.events else None
    spot = last.data["x"] if last and last.kind in (
        "tackled", "ran_out", "sack", "recovered", "downed", "kick_out") else log.frames[-1].ball[0]
    return Ending(spot, changed, bool(log.possession_changes), log.end_reason)


class RulesEngine:
    def __init__(self, ruleset: Ruleset | None = None, must_win: bool = False):
        self.rules = ruleset or Ruleset()
        self.must_win = must_win        # in the playoffs overtime goes on until somebody wins

    # --- a play from scrimmage --------------------------------------------

    def resolve(self, state: GameState, log: EventLog) -> GameState:
        """A run, pass, punt or field goal, before any penalty. Points included, clock not."""
        end, me, them = read_ending(log), state.offense, state.defense
        kick = log.first("kick")
        kind = kick.data["type"] if kick else None
        state = state.but(running=self._keeps_running(state, end, kind))
        if end.reason == "touchdown":
            return self._touchdown(state, them if end.changed else me)
        if kind == "field_goal" and not log.first("kick_blocked"):
            if end.reason == "field_goal":
                return self._kickoff_next(state.add_points(me, 3), me)
            return state.first_down(them, max(self.rules.touchback, GOAL_LINE - kick.data["x"]))
        if kind == "punt" and not end.ever_changed and end.reason in (
                "downed", "kick_out", "touchback", "whistle"):
            back = end.reason == "touchback" or end.spot >= GOAL_LINE
            return state.first_down(them, self.rules.touchback if back else GOAL_LINE - end.spot)
        if end.ever_changed:
            return self._after_change(state, log, end)
        if end.reason == "fumble_recovered" and end.spot >= GOAL_LINE:
            by = log.first("recovered").data["player"]
            return self._touchdown(state, me) if by else state.first_down(them, self.rules.touchback)
        if log.first("muff"):
            return state.first_down(me, end.spot)       # the kicking team got its own punt back
        if end.reason in ("incomplete", "throw_away"):
            return self._next_down(state, state.ball_on)
        if end.spot <= 0.0:
            return self._safety(state, them)
        return self._next_down(state, end.spot)

    def _after_change(self, state: GameState, log: EventLog, end: Ending) -> GameState:
        me, them = state.offense, state.defense
        taken = log.possession_changes[-1]
        if not end.changed:         # they took it away and gave it back
            if end.spot <= 0:
                return state.first_down(me, self.rules.touchback)
            return state.first_down(me, end.spot)
        if end.reason == "touchback" or taken.x >= GOAL_LINE and end.spot >= GOAL_LINE:
            return state.first_down(them, self.rules.touchback)
        if end.spot <= 0:           # fell on it in the end zone they were attacking
            return self._touchdown(state, them)
        # Carried back into his own end zone by his momentum: the ball goes where he got it.
        return state.first_down(them, GOAL_LINE - (min(end.spot, taken.x) if end.spot >= GOAL_LINE else end.spot))

    def _next_down(self, state: GameState, spot: float) -> GameState:
        gained = spot - state.ball_on
        if gained >= state.distance - 1e-9:
            return state.first_down(state.offense, spot)
        if state.down == 4:
            return state.first_down(state.defense, GOAL_LINE - spot).but(running=False)
        spot = max(0.5, spot)
        return state.but(down=state.down + 1, distance=state.distance - (spot - state.ball_on), ball_on=spot)

    def _touchdown(self, state: GameState, team: int) -> GameState:
        return state.add_points(team, 6).but(offense=team, phase="try", running=False, ball_on=TRY_SPOT, down=1,
                                             distance=2.0)

    @staticmethod
    def _kickoff_next(state: GameState, kicker: int) -> GameState:
        return state.but(offense=kicker, phase="kickoff", running=False, ball_on=KICKOFF_FROM, down=1, distance=10)

    def _safety(self, state: GameState, team: int) -> GameState:
        """Two points, and the team that gave them up kicks. Its kick is treated as a kickoff."""
        return self._kickoff_next(state.add_points(team, 2), state.offense)

    def _keeps_running(self, state: GameState, end: Ending, kind: str | None) -> bool:
        if kind or end.ever_changed or end.reason in ("incomplete", "throw_away"):
            return False
        if end.reason == "ran_out" and state.quarter in (2, 4, 5):
            return state.clock > self.rules.out_of_bounds_stops[state.quarter >= 4]
        return True

    # --- tries and kickoffs -----------------------------------------------

    def resolve_try(self, state: GameState, log: EventLog, points: int) -> GameState:
        end = read_ending(log)
        if points == 1:
            good = end.reason == "field_goal"
        else:
            good = end.reason == "touchdown" and not end.changed
        if good:
            state = state.add_points(state.offense, points)
        elif end.reason == "touchdown" and end.changed:
            state = state.add_points(state.defense, 2)
        return self._kickoff_next(state, state.offense)

    def resolve_kickoff(self, state: GameState, log: EventLog) -> GameState:
        end, me, them = read_ending(log), state.offense, state.defense
        state = state.but(running=False)
        if end.reason == "touchdown":
            return self._touchdown(state, them if end.changed else me)
        if not end.ever_changed:
            if end.reason in ("short_kick", "kick_out"):
                return state.first_down(them, self.rules.bad_kickoff)
            if end.reason == "touchback":
                rolled = log.first("kick_landed") and log.first("kick_landed").data["x"] < GOAL_LINE
                return state.first_down(them, self.rules.touchback if rolled else self.rules.kickoff_touchback)
            if end.reason == "fumble_recovered" and end.spot < GOAL_LINE:
                return state.first_down(me, end.spot)       # an onside kick, or a muff
            return state.first_down(them, max(1.0, GOAL_LINE - end.spot))
        return self._after_change(state, log, end)

    # --- penalties --------------------------------------------------------

    def options(self, state: GameState, log: EventLog, played: GameState) -> tuple[Foul | None, GameState | None, int]:
        """(foul, the state if it is accepted, which team decides). The caller asks that team's coach."""
        calls = [f for f in log.fouls if f.called and f.kind in self.rules.penalties]
        if not calls:
            return None, None, 0
        change = log.possession_changes[0].time if log.possession_changes else None
        kick = log.first("kick") is not None
        before = [f for f in calls if change is None or f.time < change]
        after = [f for f in calls if f not in before]
        by = lambda f: log.sides[f.player_id]
        if kick:
            before = []             # only fouls on the return matter on a kick
        if before:
            if len({by(f) for f in before}) == 2:
                return before[0], state.but(running=False), -1      # offsetting: play it over
            foul = before[0]
            side = by(foul)
            return foul, self._enforce(state, log, played, foul, side), \
                state.offense if side == "defense" else state.defense
        foul = next((f for f in after if by(f) == "defense" and f.kind == "holding"), None)
        if foul and len(log.possession_changes) == 1 and played.phase in ("play", "try"):
            spot = GOAL_LINE - max(1.0, min(foul.spot[0], GOAL_LINE - 1))   # in the returner's direction
            back = min(10.0, spot / 2)
            clean = state.but(running=False)
            return foul, clean.first_down(state.defense, spot - back), state.offense
        return None, None, 0

    def _enforce(self, state: GameState, log: EventLog, played: GameState, foul: Foul, side: str) -> GameState:
        rule = self.rules.penalties[foul.kind]
        clean = state.but(running=False)
        if side == "offense":
            spot = min(state.ball_on, foul.spot[0]) if log.first("sack") is None else state.ball_on
            spot = max(spot, state.ball_on - 3)     # behind the line it is walked off from the line
            if foul.spot[0] > state.ball_on:
                spot = state.ball_on
            to = spot - min(rule.yards, spot / 2)
            return clean.but(ball_on=to, distance=state.distance + state.ball_on - to)
        start = state.ball_on
        if rule.adds_on and played.offense == state.offense and played.phase == "play":
            start = max(state.ball_on, played.ball_on)
        elif rule.adds_on and played.phase == "try" and played.offense == state.offense:
            return played           # the touchdown is worth more
        if rule.spot:
            to = max(state.ball_on, min(foul.spot[0], GOAL_LINE - 1))
        else:
            to = start + min(rule.yards, (GOAL_LINE - start) / 2)
        if rule.first_down or to - state.ball_on >= state.distance:
            return clean.first_down(state.offense, to)
        return clean.but(ball_on=to, distance=state.distance - (to - state.ball_on))

    def dead_ball_foul(self, state: GameState, kind: str) -> GameState:
        """Before the snap, so there is no play to choose instead."""
        yards = self.rules.penalties[kind].yards
        if kind != "offside":
            back = min(yards, state.ball_on / 2)
            return state.but(ball_on=state.ball_on - back, distance=state.distance + back, running=False)
        up = min(yards, (GOAL_LINE - state.ball_on) / 2)
        if up >= state.distance:
            return state.but(running=False).first_down(state.offense, state.ball_on + up)
        return state.but(ball_on=state.ball_on + up, distance=state.distance - up, running=False)

    # --- the clock --------------------------------------------------------

    def run_clock(self, state: GameState, seconds: float) -> GameState:
        """Use up time. Ends quarters, halves and the game. The two minute warning is a free stop."""
        left = state.clock - seconds
        if state.quarter in (2, 4) and state.clock > 120 >= left:
            left, state = min(120.0, left) if not state.running else 120.0, state.but(running=False)
        if left > 0:
            return state.but(clock=left)
        if state.phase == "try" and state.quarter != 5:
            return state.but(clock=0.0)         # the try is still played
        return self.next_quarter(state)

    def next_quarter(self, state: GameState) -> GameState:
        state = state.but(running=False)
        if state.quarter in (1, 3):
            return state.but(quarter=state.quarter + 1, clock=QUARTER)
        if state.quarter == 2:
            return self._kickoff_next(state.but(quarter=3, clock=QUARTER, timeouts=(3, 3)), 1 - state.opening_kick)
        if state.quarter == 4 and state.score[0] == state.score[1]:
            return state.but(quarter=5, clock=OVERTIME, timeouts=(2, 2), phase="coin_toss")
        if state.quarter == 5 and self.must_win and state.score[0] == state.score[1]:
            return state.but(clock=OVERTIME, timeouts=(2, 2))       # play on from here
        return state.but(phase="over", clock=0.0)

    @staticmethod
    def overtime_over(state: GameState, done: set[int]) -> bool:
        """`done` holds the teams that have finished a possession. Both get one, then any lead wins.
        A score by the defense on the first possession wins at once."""
        lead = state.score[0] - state.score[1]
        if state.quarter != 5 or lead == 0 or not done:
            return False
        return len(done) == 2 or (0 if lead > 0 else 1) not in done
