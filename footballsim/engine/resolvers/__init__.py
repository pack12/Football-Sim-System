"""Resolvers decide what really happens. They use the truth and `effective_ratings`,
and along with PlaySimulator they are the only code that may change PlayState."""
from typing import Protocol

from ..state import PlayState


class Resolver(Protocol):
    def resolve(self, state: PlayState, dt: float) -> None: ...
