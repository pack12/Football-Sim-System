"""Receiver against press coverage (diagram 33), including the five-yard contact rule."""
from __future__ import annotations

import random

from ..actions import PressTechnique, Release
from ..geometry import clamp
from ..state import DisabledReason, HandFight, PlayerAgent, PlayState
from .fouls import FoulModel

HANDS_RANGE = 1.5
CONTACT_LIMIT = 5.0


class PressModel:
    def __init__(self, rng: random.Random, fouls: FoulModel):
        self.rng = rng
        self.fouls = fouls

    def resolve(self, state: PlayState, dt: float) -> None:
        for fight in list(state.hand_fights):
            self._continue_fight(state, fight, dt)
        for corner in state.agents.values():
            if corner.press is None:
                continue
            receiver = state.agents[corner.assignment.receiver_id]
            if receiver.release is None or receiver.velocity.length < 1.0:
                continue
            if (receiver.position - corner.position).length <= HANDS_RANGE:
                self._contact(state, corner, receiver)

    def _contact(self, state: PlayState, corner: PlayerAgent, receiver: PlayerAgent) -> None:
        technique, guess = corner.press.technique, corner.press.guess
        corner.press = None     # one attempt per play
        if technique is PressTechnique.BAIL:
            return
        edge = self._edge(corner, receiver)
        if technique is PressTechnique.JAM:
            chance = 0.62 + edge - (0.15 if receiver.release is Release.HESITATE else 0)
            whiff = 0.5
        else:
            chance = 0.88 + edge / 2 if guess is receiver.release else 0.0
            whiff = 0.25
        won = self.rng.random() < clamp(chance, 0.0, 0.95)
        if won:
            state.hand_fights.append(HandFight(receiver.id, corner.id, state.time))
        else:
            state.disable(corner, whiff, DisabledReason.OFF_BALANCE)
        state.log.add(state.time, "press", receiver=receiver.id, technique=technique.value,
                      release=receiver.release.value, corner_won=won)

    def _continue_fight(self, state: PlayState, fight: HandFight, dt: float) -> None:
        corner, receiver = state.agents[fight.corner_id], state.agents[fight.receiver_id]
        if receiver.position.x - state.line > CONTACT_LIMIT and not fight.foul_checked:
            fight.foul_checked = True
            # A disciplined corner lets go at five yards.
            if self.rng.random() < 0.75 - 0.006 * corner.effective_ratings.awareness:
                self.fouls.call(state, "illegal_contact", corner)
            self._break(state, fight)
            return
        per_second = clamp(2.4 - 5 * self._edge(corner, receiver), 0.8, 6.0)
        if self.rng.random() < per_second * dt:
            self._break(state, fight)

    @staticmethod
    def _break(state: PlayState, fight: HandFight) -> None:
        state.log.add(state.time, "press_broken", receiver=fight.receiver_id,
                      seconds=round(state.time - fight.started_at, 2))
        state.hand_fights.remove(fight)

    @staticmethod
    def _edge(corner: PlayerAgent, receiver: PlayerAgent) -> float:
        """Corner's advantage; 20 rating points is about 0.12."""
        c, r = corner.effective_ratings, receiver.effective_ratings
        skill = c.skill("press") - r.skill("release")
        return 0.006 * (0.75 * skill + 0.25 * (c.strength - r.strength))
