"""Where the game stands between plays."""
from __future__ import annotations

from dataclasses import dataclass, field, replace

QUARTER, OVERTIME = 900.0, 600.0
TOUCHBACK, KICKOFF_TOUCHBACK, BAD_KICKOFF = 20.0, 35.0, 40.0


@dataclass(frozen=True)
class GameState:
    """`ball_on` is yards from the offense's own goal line. Teams are 0 (home) and 1 (away).

    Frozen, so a coach can ask "what if" about a state without being able to change the game.
    """
    offense: int = 0
    down: int = 1
    distance: float = 10.0
    ball_on: float = 30.0
    score: tuple[int, int] = (0, 0)
    quarter: int = 1
    clock: float = QUARTER
    running: bool = False               # does the clock run until the next snap?
    timeouts: tuple[int, int] = (3, 3)
    phase: str = "play"                 # play, kickoff, try or over
    opening_kick: int = 0               # who kicked off first; the other one kicks the second half

    @property
    def defense(self) -> int:
        return 1 - self.offense

    @property
    def lead(self) -> int:
        """The offense's."""
        return self.score[self.offense] - self.score[self.defense]

    @property
    def seconds_left(self) -> float:
        """In the game. Overtime is its own short game."""
        return self.clock + max(0, 4 - self.quarter) * QUARTER

    @property
    def half_left(self) -> float:
        return self.clock + (QUARTER if self.quarter in (1, 3) else 0.0)

    def but(self, **changes) -> GameState:
        return replace(self, **changes)

    def add_points(self, team: int, points: int) -> GameState:
        score = list(self.score)
        score[team] += points
        return self.but(score=tuple(score))

    def first_down(self, team: int, ball_on: float) -> GameState:
        ball_on = max(1.0, min(99.0, ball_on))
        return self.but(offense=team, ball_on=ball_on, down=1, distance=min(10.0, 100 - ball_on),
                        phase="play")
