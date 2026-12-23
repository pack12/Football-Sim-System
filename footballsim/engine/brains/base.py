"""What every brain shares."""
from __future__ import annotations

import random
from abc import ABC, abstractmethod

from ..actions import Action, CatchAction, CatchStyle, MoveAction
from ..assignments import Assignment
from ..geometry import Vec2, clamp
from ..memory import MatchupMemory
from ..players import Player, Ratings
from ..resolvers.movement import arrival_time, top_speed
from ..state import Cue
from ..view import PlayerView
from ..weapons import Hook, own

CATCH_WINDOW = 0.25


class Brain(ABC):
    def __init__(self, id: str, ratings: Ratings, tendencies, assignment: Assignment,
                 rng: random.Random, memory: MatchupMemory):
        self.id = id
        self.ratings = ratings
        self.tendencies = tendencies
        self.assignment = assignment
        self.rng = rng
        self.memory = memory
        self.player: Player | None = None       # himself, once `arm` has been called

    def arm(self, player: Player, is_run: bool) -> None:
        """Tells him which Weapon he has. `is_run` is only for a man who reads minds."""
        self.player = player

    def bend(self, hook: Hook, value: float) -> float:
        return own(self.player, hook, value) if self.player else value

    def act(self, view: PlayerView) -> Action:
        """A ball on the ground comes before every other job."""
        if view.loose_ball and (view.loose_ball - view.me.position).length < 12:
            return MoveAction(view.loose_ball)
        return self.decide(view)

    @abstractmethod
    def decide(self, view: PlayerView) -> Action: ...

    def notice_delay(self, cue: Cue, fooled: bool) -> float:
        """Seconds until he notices. `fooled` means he believed an earlier fake by the source."""
        return max(0.05, self.rng.gauss(0.36 - 0.002 * self.ratings.awareness, 0.03))

    def believes_cue(self, cue: Cue) -> bool:
        return True

    def tendency(self, name: str) -> float:
        """50, meaning no effect, for a job outside his position, such as a safety on a blitz."""
        return getattr(self.tendencies, name, 50)

    # --- shared by anyone who can catch ---

    def _play_ball(self, view: PlayerView) -> Action:
        spot, eta = view.ball_estimate
        me = view.me
        if eta <= CATCH_WINDOW and not me.catching:
            miss = (spot - (me.position + me.velocity * eta)).length
            if miss < 2.0:
                return CatchAction(self._catch_style(view, miss))
        top = top_speed(self.ratings)
        if arrival_time(me.position, me.velocity, spot, top) > eta * 0.85:
            return MoveAction(spot)     # late or cutting it close: sprint
        needed = (spot - me.position).length / max(eta, 0.1)
        return MoveAction(spot, clamp(needed / top, 0.0, 1.0))

    def _catch_style(self, view: PlayerView, miss: float) -> CatchStyle:
        if miss > 1.2:
            return CatchStyle.DIVE
        crowded = any((a.position - view.me.position).length < 1.5 for a in view.visible_agents)
        if crowded and self.ratings.skill("jumping") > 65:
            return CatchStyle.HIGH_POINT
        if miss < 0.35 and self.ratings.skill("catching") < 65:
            return CatchStyle.BODY
        return CatchStyle.HANDS
