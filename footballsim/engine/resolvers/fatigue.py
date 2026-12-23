"""Energy, and how energy and morale turn base ratings into effective ones."""
from __future__ import annotations

from dataclasses import replace

from ..geometry import clamp
from ..players import PlayerCondition, Ratings
from ..state import PlayState
from .movement import top_speed

MORALE_CAP = 0.03       # design rule 10


class FatigueModel:
    def effective(self, ratings: Ratings, condition: PlayerCondition, morale: float) -> Ratings:
        body = 0.85 + 0.15 * condition.energy
        mood = 1 + clamp((morale - 50) / 50, -1, 1) * MORALE_CAP
        focus = (0.95 + 0.05 * condition.energy) * mood
        # Morale is effort and focus, so it never touches raw speed, strength or agility.
        return replace(
            ratings,
            speed=ratings.speed * body, strength=ratings.strength * body,
            agility=ratings.agility * body, awareness=ratings.awareness * focus,
            skills={k: v * focus for k, v in ratings.skills.items()},
        )

    def resolve(self, state: PlayState, dt: float) -> None:
        """Drain. Effective ratings are fixed at the snap and refreshed between plays."""
        for a in state.agents.values():
            effort = a.velocity.length / top_speed(a.effective_ratings)
            if state.block_with(a.id):
                effort = max(effort, 0.8)       # a stalemate is still hard work
            cost = 0.012 * effort ** 2 * (1.5 - a.player.ratings.stamina / 100) * dt
            a.condition.energy = max(0.0, a.condition.energy - cost)

    def recover(self, condition: PlayerCondition, seconds: float) -> None:
        rate = 0.0006 * (0.5 + condition.player.ratings.stamina / 100)
        condition.energy = min(1.0, condition.energy + rate * seconds)
