"""Build step 3: full pass plays, 11 on 11."""
from __future__ import annotations

import random
from dataclasses import dataclass

from .drills import LINE
from .engine.events import EventLog
from .engine.memory import MatchupMemory
from .engine.players import (Player, PlayerCondition, make_cb, make_dt, make_edge, make_lb, make_ol,
                             make_qb, make_rb, make_s, make_te, make_wr)
from .engine.playbook import (CONCEPTS, COVERAGES, FRONT_SPOTS, LINE_SPOTS, line_up_defense,
                              line_up_offense)
from .engine.resolvers.blocking import LineChemistry
from .engine.resolvers.fatigue import FatigueModel
from .engine.simulator import LineUp, PlaySimulator
from .engine.state import Side

MAKERS = {"QB": make_qb, "RB": make_rb, "TE": make_te, "X": make_wr, "Z": make_wr, "H": make_wr,
          **{id: make_ol for id in LINE_SPOTS}, "RE": make_edge, "LE": make_edge, "NT": make_dt,
          "DT": make_dt, "MLB": make_lb, "WLB": make_lb, "CB1": make_cb, "CB2": make_cb,
          "NB": make_cb, "FS": make_s, "SS": make_s}
BETWEEN_PLAYS = 35.0


@dataclass(frozen=True)
class PassResult:
    """Read from the EventLog only."""
    concept: str
    coverage: str
    outcome: str            # catch, incomplete, interception, sack, scramble or throw_away
    detail: str             # why it fell incomplete, or how the run ended
    yards: float
    air_yards: float        # where the pass was aimed, from the line
    after_catch: float
    target: str | None
    read: int | None        # 0 is the first read
    throw_time: float | None
    separation: float | None    # nearest defender when the receiver touches it
    pressured: bool
    missed_tackles: int
    fumble: bool
    log: EventLog


class PassGame:
    """The same 22 players, play after play."""

    def __init__(self, seed: int = 1, players: dict[str, Player] | None = None):
        self.rng = random.Random(seed)
        self.fatigue = FatigueModel()
        self.simulator = PlaySimulator(self.rng, self.fatigue, LineChemistry())
        self.memory = MatchupMemory()
        self.men = {id: PlayerCondition((players or {}).get(id) or make(id))
                    for id, make in MAKERS.items()}

    def run(self, concept: str, coverage: str, press: bool = False, stunt: str | None = None,
            help_on: str | None = None) -> PassResult:
        offense = line_up_offense(CONCEPTS[concept], LINE, help_on)
        defense = line_up_defense(COVERAGES[coverage], LINE, press, stunt)
        men = [LineUp(id, side, self.men[id], job, spot)
               for side, spots in ((Side.OFFENSE, offense), (Side.DEFENSE, defense))
               for id, (spot, job) in spots.items()]
        log = self.simulator.simulate(men, LINE, self.memory)
        self.memory.record(log)
        for c in self.men.values():
            self.fatigue.recover(c, BETWEEN_PLAYS)
        return summarize_pass(concept, coverage, log)


def summarize_pass(concept: str, coverage: str, log: EventLog) -> PassResult:
    throw, caught = log.first("throw"), log.first("catch")
    kinds = [e.kind for e in log.events]
    spot = next((e.data["x"] for e in reversed(log.events)
                 if e.kind in ("tackled", "ran_out", "touchdown", "sack", "recovered")), LINE)
    outcome, detail = log.end_reason, log.end_reason
    if caught:
        outcome = "catch"
    elif outcome.startswith("fumble"):
        outcome = "scramble" if "scramble" in kinds else "sack"
    elif "scramble" in kinds and outcome != "sack":
        outcome = "scramble"
    elif outcome == "incomplete":
        detail = next((k for k in kinds if k in ("batted", "out_of_bounds", "drop", "broken_up")),
                      "off_target")
    touch = log.first("touch")
    target = throw.data["target"] if throw else None
    reads = CONCEPTS[concept].reads
    yards = spot - LINE if caught or outcome in ("sack", "scramble") else 0.0
    return PassResult(
        concept, coverage, outcome, detail, yards, throw.data["x"] - LINE if throw else 0.0,
        yards - (caught.data["x"] - LINE) if caught else 0.0, target,
        reads.index(target) if target else None, throw.time if throw else None,
        touch.data["gap"] if touch else None, bool(log.pressure_credit),
        kinds.count("missed_tackle") + kinds.count("broken_tackle"), "fumble" in kinds, log)


def run_passes(job: tuple[str, str], seed: int, reps: int, players=None) -> list[PassResult]:
    """Half the man coverage snaps are press."""
    game = PassGame(seed, players)
    return [game.run(*job, press=i % 2 == 1) for i in range(reps)]


def run_mix(seed: int, reps: int, players=None) -> list[PassResult]:
    """Calls drawn at normal usage rates, so the totals can be compared with real seasons."""
    game = PassGame(seed, players)
    calls = random.Random(seed + 1000)
    pick = lambda book: calls.choices(list(book), [c.usage for c in book.values()])[0]
    return [game.run(pick(CONCEPTS), pick(COVERAGES), press=calls.random() < 0.35,
                     stunt=calls.choice(["tackle_end", "end_tackle"]) if calls.random() < 0.2 else None)
            for _ in range(reps)]
