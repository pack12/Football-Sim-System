"""What players learn about each other during a game. Lives in GameState, not PlayState."""
from __future__ import annotations

from collections import Counter, defaultdict
from enum import Enum

from .actions import Release, RushMove, SetDepth
from .events import EventLog


class Habit(Enum):
    RELEASE = "release"
    RUSH_MOVE = "rush_move"     # his opening move
    COUNTER = "counter"
    PASS_SET = "pass_set"


OPTIONS = {Habit.RELEASE: Release, Habit.RUSH_MOVE: RushMove, Habit.PASS_SET: SetDepth,
           Habit.COUNTER: RushMove}


class MatchupMemory:
    PRIOR = 2.0     # imagined earlier reps of each option, so one rep proves little

    def __init__(self):
        self.habits: dict[tuple[Habit, str], Counter] = defaultdict(Counter)

    def record(self, log: EventLog) -> None:
        for e in log.events:
            if e.kind == "press":
                self._saw(Habit.RELEASE, e.data["receiver"], e.data["release"])
            elif e.kind == "contact":
                self._saw(Habit.RUSH_MOVE, e.data["rusher"], e.data["move"])
                self._saw(Habit.PASS_SET, e.data["blocker"], e.data["set"])
            elif e.kind == "counter":
                self._saw(Habit.COUNTER, e.data["rusher"], e.data["move"])

    def _saw(self, habit: Habit, player_id: str, choice: str) -> None:
        self.habits[habit, player_id][OPTIONS[habit](choice)] += 1

    def expect(self, habit: Habit, player_id: str) -> dict[Enum, float]:
        seen, options = self.habits[habit, player_id], list(OPTIONS[habit])
        total = sum(seen.values()) + self.PRIOR * len(options)
        return {o: (seen[o] + self.PRIOR) / total for o in options}
