"""Build step 4: run plays, 11 on 11."""
from __future__ import annotations

import random
from dataclasses import dataclass

from .drills import LINE
from .engine.events import EventLog
from .engine.playbook import COVERAGES, RUNS, line_up_defense, line_up_run
from .engine.simulator import LineUp
from .engine.state import Side
from .passplay import BETWEEN_PLAYS, PassGame



@dataclass(frozen=True)
class RunResult:
    """Read from the EventLog only."""
    run: str
    coverage: str
    side: float
    yards: float
    before_contact: float       # where the first defender got hold of him or missed him
    missed_tackles: int
    fumble: bool
    lost: bool
    end: str
    tackler: str | None
    log: EventLog


class RunGame(PassGame):
    """The same 22 players as a passing game, so both can share one session."""

    def run_ball(self, run: str, coverage: str, side: float = 1.0) -> RunResult:
        defense = line_up_defense(COVERAGES[coverage], LINE)
        offense = line_up_run(RUNS[run], side, LINE, {id: spot for id, (spot, _) in defense.items()})
        men = [LineUp(id, team, self.men[id], job, spot)
               for team, spots in ((Side.OFFENSE, offense), (Side.DEFENSE, defense))
               for id, (spot, job) in spots.items()]
        log = self.simulator.simulate(men, LINE, self.memory)
        self.memory.record(log)
        for c in self.men.values():
            self.fatigue.recover(c, BETWEEN_PLAYS)
        return summarize_run(run, coverage, side, log)


def summarize_run(run: str, coverage: str, side: float, log: EventLog) -> RunResult:
    end = next(e for e in reversed(log.events)
               if e.kind in ("tackled", "ran_out", "touchdown", "sack", "recovered"))
    kinds = [e.kind for e in log.events]
    first = next((e for e in log.events if e.kind in ("wrapped", "missed_tackle")), None)
    at = log.frames[round(first.time / 0.1)].players["RB"][0] if first else end.data["x"]
    fumble = log.first("fumble")
    return RunResult(
        run, coverage, side, (fumble or end).data["x"] - LINE if fumble and log.end_reason == "fumble_lost"
        else end.data["x"] - LINE, at - LINE,
        kinds.count("missed_tackle") + kinds.count("broken_tackle"), fumble is not None,
        log.end_reason == "fumble_lost", log.end_reason, end.data.get("player") or end.data.get("rusher"), log)


def run_run_mix(seed: int, reps: int, players=None, run: str | None = None,
                coverage: str | None = None) -> list[RunResult]:
    """Runs and coverages drawn at normal usage rates, to both sides."""
    game = RunGame(seed, players)
    calls = random.Random(seed + 2000)
    pick = lambda book: calls.choices(list(book), [c.usage for c in book.values()])[0]
    return [game.run_ball(run or pick(RUNS), coverage or pick(COVERAGES), calls.choice((1.0, -1.0)))
            for _ in range(reps)]
