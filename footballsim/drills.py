"""Practice setups. Build step 1: one receiver against one cornerback, no pass rush."""
from __future__ import annotations

import random
from dataclasses import dataclass

from .engine.assignments import (Dropback, ManCoverage, PassRush, Protection, Stunt,
                                 make_route)
from .engine.events import EventLog
from .engine.geometry import Vec2
from .engine.memory import MatchupMemory
from .engine.playbook import FRONT_SPOTS, LINE_SPOTS, MIDDLE, STUNTS
from .engine.players import Player, PlayerCondition, make_cb, make_dt, make_edge, make_ol, make_qb, make_wr
from .engine.resolvers.blocking import LineChemistry
from .engine.resolvers.fatigue import FatigueModel
from .engine.simulator import LineUp, PlaySimulator
from .engine.state import Side

LINE = 30.0
RECEIVER_Y = 12.0       # the offense's right side; the middle of the field is toward +y
BETWEEN_REPS = 60.0     # seconds of rest


@dataclass(frozen=True)
class RepResult:
    """Read from the EventLog only."""
    route: str
    outcome: str                    # catch, interception, incomplete or throw_away
    detail: str                     # why a pass fell incomplete
    separation_at_throw: float | None
    separation_at_arrival: float | None
    contested: bool
    throw_time: float | None
    yards: float
    fouls: int
    log: EventLog


class OneOnOne:
    """The same players rep after rep, so fatigue and MatchupMemory carry over."""

    def __init__(self, seed: int = 1, wr: Player | None = None, cb: Player | None = None,
                 qb: Player | None = None):
        self.rng = random.Random(seed)
        self.fatigue = FatigueModel()
        self.simulator = PlaySimulator(self.rng, self.fatigue)
        self.memory = MatchupMemory()
        self.qb, self.wr, self.cb = (
            PlayerCondition(p) for p in (qb or make_qb(), wr or make_wr(), cb or make_cb()))

    def run(self, route: str, press: bool = False) -> RepResult:
        start = Vec2(LINE - 0.5, RECEIVER_Y)
        corner_at = Vec2(LINE + (1.2 if press else 6.5), RECEIVER_Y + (0.2 if press else 0.5))
        log = self.simulator.simulate([
            LineUp("QB", Side.OFFENSE, self.qb, Dropback(Vec2(LINE - 7, 26.7), ("WR",)),
                   Vec2(LINE - 5, 26.7)),
            LineUp("WR", Side.OFFENSE, self.wr, make_route(route, start, 1.0), start),
            LineUp("CB", Side.DEFENSE, self.cb, ManCoverage("WR", 1.0, press), corner_at),
        ], LINE, self.memory, stop_at_catch=True)
        self.memory.record(log)
        for c in (self.qb, self.wr, self.cb):
            self.fatigue.recover(c, BETWEEN_REPS)
        return summarize(route, log)


def summarize(route: str, log: EventLog) -> RepResult:
    throw, last = log.first("throw"), log.frames[-1].players
    kinds = [e.kind for e in log.events]
    touches = [e for e in log.events if e.kind == "touch"]
    detail = ""
    if log.end_reason == "incomplete":
        # The first cause counts: a pass the corner tipped is not the receiver's drop.
        detail = next((k for k in kinds if k in ("out_of_bounds", "drop", "broken_up")), "off_target")
    gap = ((last["WR"][0] - last["CB"][0]) ** 2 + (last["WR"][1] - last["CB"][1]) ** 2) ** 0.5
    caught = log.first("catch")
    return RepResult(
        route, log.end_reason, detail,
        throw.data["separation"] if throw else None, gap if throw else None,
        any(t.data["contested"] for t in touches), throw.time if throw else None,
        caught.data["x"] - LINE if caught else 0.0, sum(f.called for f in log.fouls), log)



@dataclass(frozen=True)
class RushResult:
    """Read from the EventLog only. Times are None when it never happened."""
    outcome: str                        # sack or whistle
    end_time: float
    pressure_time: float | None
    beaten_at: dict[str, float]         # blocker -> when his man got free
    won_at: dict[str, float]            # rusher -> when he got free
    fault: tuple[str, ...]              # who gave up the first pressure
    holding_calls: int
    exchange_clean: bool | None
    log: EventLog


class PassRushDrill:
    """Five blockers against four rushers. The quarterback just holds the ball."""

    def __init__(self, seed: int = 1, players: dict[str, Player] | None = None,
                 shared_snaps: int = 300):
        self.rng = random.Random(seed)
        self.fatigue = FatigueModel()
        self.simulator = PlaySimulator(self.rng, self.fatigue, LineChemistry(shared_snaps))
        self.memory = MatchupMemory()
        makers = {"QB": make_qb, "RE": make_edge, "LE": make_edge, "NT": make_dt, "DT": make_dt}
        ids = ("QB", *LINE_SPOTS, *FRONT_SPOTS)
        self.men = {id: PlayerCondition((players or {}).get(id) or makers.get(id, make_ol)(id))
                    for id in ids}

    def run(self, stunt: str | None = None, help_on: str | None = None,
            whistle: float = 4.0) -> RushResult:
        spots = {id: Vec2(LINE + x, MIDDLE + y) for id, (x, y) in {**LINE_SPOTS, **FRONT_SPOTS}.items()}
        front = {id: spots[id] for id in FRONT_SPOTS}
        pocket = Vec2(LINE - 7.5, MIDDLE)
        blocks = Protection(pocket, help_on).assign({id: spots[id] for id in LINE_SPOTS}, front)
        pair = STUNTS[stunt] if stunt else ()
        men = [LineUp("QB", Side.OFFENSE, self.men["QB"], Dropback(pocket, ()),
                      Vec2(LINE - 5, MIDDLE))]
        men += [LineUp(id, Side.OFFENSE, self.men[id], blocks[id], spots[id]) for id in LINE_SPOTS]
        for id in FRONT_SPOTS:
            partner = pair[1 - pair.index(id)] if id in pair else None
            men.append(LineUp(id, Side.DEFENSE, self.men[id], PassRush(
                front[id], 1.0 if front[id].y > MIDDLE else -1.0,
                front[partner].y if partner else None, Stunt(*pair) if partner else None), front[id]))
        log = self.simulator.simulate(men, LINE, self.memory, whistle)
        self.memory.record(log)
        for c in self.men.values():
            self.fatigue.recover(c, BETWEEN_REPS)
        return summarize_rush(log)


def summarize_rush(log: EventLog) -> RushResult:
    free = [e for e in log.events if e.kind == "rusher_free"]
    credit = log.pressure_credit[0] if log.pressure_credit else None
    exchange = log.first("exchange")
    return RushResult(
        log.end_reason, log.end_time, credit.time if credit else None,
        {e.data["blocker"]: e.time for e in reversed(free)},
        {e.data["rusher"]: e.time for e in reversed(free)},
        credit.at_fault if credit else (),
        sum(f.kind == "holding" and f.called for f in log.fouls),
        exchange.data["clean"] if exchange else None, log)


def run_rush(options: dict, seed: int, reps: int) -> list[RushResult]:
    session = PassRushDrill(seed)
    return [session.run(**options) for _ in range(reps)]


def run_route(name: str, seed: int, reps: int, press: bool) -> list[RepResult]:
    session = OneOnOne(seed)
    return [session.run(name, press) for _ in range(reps)]
