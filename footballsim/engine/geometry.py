"""Field geometry. Units are yards and seconds.

x runs downfield, y runs across the field from 0 to FIELD_WIDTH.
The offense always attacks toward +x.
"""
from __future__ import annotations

import math
from typing import NamedTuple

FIELD_WIDTH = 160 / 3
GOAL_LINE, BACK_LINE = 100.0, 110.0      # the offense's own end zone runs from -10 to 0


class Vec2(NamedTuple):
    """Immutable. A NamedTuple because millions are made per game and it is the fastest to build."""
    x: float = 0.0
    y: float = 0.0

    def __add__(self, o: Vec2) -> Vec2:
        return Vec2(self.x + o.x, self.y + o.y)

    def __sub__(self, o: Vec2) -> Vec2:
        return Vec2(self.x - o.x, self.y - o.y)

    def __mul__(self, k: float) -> Vec2:
        return Vec2(self.x * k, self.y * k)

    def dot(self, o: Vec2) -> float:
        return self.x * o.x + self.y * o.y

    @property
    def length(self) -> float:
        return math.hypot(self.x, self.y)

    @property
    def angle(self) -> float:
        return math.atan2(self.y, self.x)

    def unit(self) -> Vec2:
        n = self.length
        return Vec2(self.x / n, self.y / n) if n > 1e-9 else Vec2()

    def limited(self, most: float) -> Vec2:
        n = self.length
        return self * (most / n) if n > most else self


def angle_between(a: Vec2, b: Vec2) -> float:
    """Unsigned angle in radians, 0 to pi. Zero if either vector is zero."""
    if a.length < 1e-9 or b.length < 1e-9:
        return 0.0
    return math.acos(clamp(a.unit().dot(b.unit()), -1.0, 1.0))


def in_bounds(p: Vec2) -> bool:
    return 0.0 < p.y < FIELD_WIDTH and GOAL_LINE - BACK_LINE < p.x < BACK_LINE


def turned_around(p: Vec2) -> Vec2:
    """The same spot as seen by the team going the other way."""
    return Vec2(GOAL_LINE - p.x, FIELD_WIDTH - p.y)


def clamp(v: float, low: float, high: float) -> float:
    return max(low, min(high, v))
