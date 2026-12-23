"""Route timing: what a route looks like when nothing disturbs it.

The receiver uses `route_move` to run it. The quarterback has practised with him, so he
uses `RouteSchedule` to know where the receiver should be at any moment.
"""
from __future__ import annotations

import math

from .actions import MoveAction
from .assignments import Route
from .geometry import Vec2, angle_between
from .players import Ratings
from .resolvers.movement import cut_rate, next_velocity, top_speed, wanted_velocity

STEP = 0.1
POINT_RADIUS = 0.5
BREAK_ANGLE = math.radians(20)


def route_move(route: Route, index: int, position: Vec2, ratings: Ratings) -> MoveAction:
    """Run toward the next point, slowing in time to make the break."""
    if index >= len(route.points):
        return MoveAction(route.points[-1].position, 0.3)
    point = route.points[index]
    top = top_speed(ratings)
    carry = point.speed * top
    gap = (point.position - position).length
    fastest = math.sqrt(carry ** 2 + 2 * 0.8 * cut_rate(ratings) * gap)
    return MoveAction(point.position, min(1.0, fastest / top))


def reached(route: Route, index: int, position: Vec2) -> bool:
    if index >= len(route.points):
        return False
    point = route.points[index].position
    if (point - position).length < POINT_RADIUS:
        return True
    if index == len(route.points) - 1:
        return False
    # Also counts once he is level with the point, so contact cannot make him circle back.
    start = route.points[index - 1].position if index else Vec2(point.x - 1, point.y)
    return (position - point).dot((point - start).unit()) >= 0


def is_break(route: Route, index: int) -> bool:
    """Does the route change direction at this point?"""
    if index >= len(route.points) - 1:
        return False
    here = route.points[index].position
    before = route.points[index - 1].position if index else Vec2(here.x - 1, here.y)
    return angle_between(here - before, route.points[index + 1].position - here) > BREAK_ANGLE


class RouteSchedule:
    LENGTH = 7.0

    def __init__(self, route: Route, start: Vec2, ratings: Ratings, get_off: float = 0.1):
        self.positions = [start] * (1 + round(get_off / STEP))
        self.break_times: list[float] = []
        self.ready = route.ready
        position, velocity, index = start, Vec2(), 0
        while len(self.positions) * STEP < self.LENGTH:
            move = route_move(route, index, position, ratings)
            before = velocity
            velocity = next_velocity(
                velocity, wanted_velocity(position, move, top_speed(ratings)), ratings, STEP)
            position = position + (before + velocity) * (STEP / 2)
            self.positions.append(position)
            if reached(route, index, position):
                if is_break(route, index):
                    self.break_times.append((len(self.positions) - 1) * STEP)
                index += 1

    def at(self, time: float) -> Vec2:
        spot = max(0.0, time) / STEP
        i = min(int(spot), len(self.positions) - 2)
        part = min(1.0, spot - i)
        return self.positions[i] * (1 - part) + self.positions[i + 1] * part

    def time_behind(self, position: Vec2, now: float, last: float) -> float:
        """How late he is, from the closest scheduled spot. `last` keeps it from jumping."""
        high = min(round(now / STEP), len(self.positions) - 1)
        low = max(0, round((now - last) / STEP) - 4)
        best = min(range(low, high + 1),
                   key=lambda i: ((self.positions[i] - position).length, -i))
        return max(0.0, now - best * STEP)
