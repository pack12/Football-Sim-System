"""Fouls. A foul always happened; `called` says whether an official saw it."""
from __future__ import annotations

import random

from ..events import Foul
from ..geometry import turned_around
from ..state import PlayerAgent, PlayState

CALLED = {"illegal_contact": 0.6, "holding": 0.45, "pass_interference": 0.75, "face_mask": 0.7,
          "roughing_passer": 0.8, "offensive_interference": 0.6, "unnecessary_roughness": 0.8}


class FoulModel:
    def __init__(self, rng: random.Random):
        self.rng = rng

    def call(self, state: PlayState, kind: str, player: PlayerAgent) -> None:
        state.log.fouls.append(Foul(
            kind, player.id, tuple(turned_around(player.position) if state.log.turned else player.position),
            round(state.time, 3),
            self.rng.random() < CALLED[kind]))
