"""Making a tackle (diagram 30): position, contact, then a short struggle."""
from __future__ import annotations

import math
import random

from ..actions import Evade
from ..geometry import clamp
from ..state import DisabledReason, PlayerAgent, PlayState, TackleEngagement
from ..weapons import Hook, bend, has
from .blocking import BlockModel
from .loose_ball import drop_ball

REACH = 1.1
DIVE = 1.6
STRIP = 0.018       # fumbles per hit for an average runner


class TackleModel:
    def __init__(self, rng: random.Random, blocking: BlockModel):
        self.rng = rng
        self.blocking = blocking

    def resolve(self, state: PlayState, dt: float) -> None:
        if state.carrier_id is None:
            return
        carrier = state.agents[state.carrier_id]
        for tackler in state.opponents(carrier):
            gap = (tackler.position - carrier.position).length
            if state.time < tackler.disabled_until or gap > DIVE:
                continue
            if state.carrier_id is None:
                return      # it just came out
            if state.tackle and tackler.id in state.tackle.tackler_ids:
                continue
            # Leaving his feet is the last resort of a man who is not going to catch him.
            behind = tackler.position.x < carrier.position.x - 0.5
            if gap > REACH and not (behind and tackler.tackle and state.block_with(tackler.id) is None):
                continue
            if block := state.block_with(tackler.id):
                # He has to reach around the man blocking him.
                if block.run:
                    reach = bend(state, tackler, Hook.PLUG, 4.5 * dt * (max(block.leverage, 30 * has(tackler.player, Hook.PLUG)) / 100) ** 1.5)
                    if self.rng.random() < reach:
                        self._contact(state, tackler, carrier, arm=True)
                elif self.rng.random() < 2.0 * dt * (block.leverage / 100) ** 2 \
                        and self.rng.random() < bend(state, carrier, Hook.TACKLED, 1.0):
                    self._wrap(state, tackler, carrier)
            elif tackler.tackle and tackler.tackle.carrier_id == carrier.id:
                self._contact(state, tackler, carrier, diving=gap > REACH)
        if state.tackle and state.carrier_id:
            self._struggle(state, carrier, dt)

    def _contact(self, state: PlayState, tackler: PlayerAgent, carrier: PlayerAgent,
                 diving: bool = False, arm: bool = False) -> None:
        if state.tackle:    # already held up, so there is nothing to miss
            self._wrap(state, tackler, carrier)
            return
        t, c = tackler.effective_ratings, carrier.effective_ratings
        evade = carrier.evade if state.time < carrier.evade_until else None
        dodge = c.skill("break_tackle" if evade is Evade.POWER else "elusiveness")
        chance = 0.96 + 0.005 * (t.skill("tackling") - dodge)
        if diving:
            chance -= 0.35
        if arm:
            chance -= 0.3
        if evade is Evade.POWER:
            chance -= 0.05 + 0.0008 * (carrier.player.body.weight - tackler.player.body.weight)
        elif evade is Evade.JUKE:
            chance -= 0.03 if tackler.tackle and tackler.tackle.controlled else 0.08
        chance = bend(state, carrier, Hook.TACKLED, clamp(chance, 0.35, 0.985))
        if carrier.shaken and has(carrier.player, Hook.RUN_THROUGH):
            chance -= carrier.shaken * bend(state, carrier, Hook.RUN_THROUGH, 0.0)
        if self.rng.random() < chance:
            self._wrap(state, tackler, carrier)
            return
        if arm:     # he ran through it, and the block goes on
            carrier.velocity = carrier.velocity * 0.8
            return
        state.disable(tackler, 0.8, DisabledReason.OFF_BALANCE)
        carrier.shaken += 1
        if evade is Evade.JUKE and has(carrier.player, Hook.FREEZE_NEXT):
            self._freeze_next(state, tackler, carrier)
        tackler.tackle = None
        carrier.velocity = carrier.velocity * 0.75
        state.log.add(state.time, "missed_tackle", player=tackler.id, carrier=carrier.id,
                      evade=evade.value if evade else None)

    @staticmethod
    def _freeze_next(state: PlayState, beaten: PlayerAgent, carrier: PlayerAgent) -> None:
        near = [d for d in state.opponents(carrier) if d is not beaten and state.block_with(d.id) is None
                and (d.position - carrier.position).length < 8 and d.position.x > carrier.position.x - 1]
        if near:
            man = min(near, key=lambda d: (d.position - carrier.position).length)
            state.disable(man, bend(state, carrier, Hook.FREEZE_NEXT, 0.0), DisabledReason.OFF_BALANCE)

    def _wrap(self, state: PlayState, tackler: PlayerAgent, carrier: PlayerAgent) -> None:
        if state.tackle is None:
            state.tackle = TackleEngagement([tackler.id], 45 + self.rng.gauss(0, 12), carrier.position.x)
            state.log.add(state.time, "wrapped", player=tackler.id, carrier=carrier.id)
            if self.rng.random() < 0.0085 - 0.00006 * tackler.effective_ratings.awareness:
                self.blocking.fouls.call(state, "face_mask", tackler)
            elif self.rng.random() < 0.006:
                self.blocking.fouls.call(state, "unnecessary_roughness", tackler)
        else:
            state.tackle.tackler_ids.append(tackler.id)
        self._strip(state, tackler, carrier, first=len(state.tackle.tackler_ids) == 1)

    def _strip(self, state: PlayState, tackler: PlayerAgent, carrier: PlayerAgent, first: bool) -> None:
        """Hits knock balls loose. A quarterback who never tucked it away is the easiest victim."""
        chance = STRIP * math.exp((70 - carrier.effective_ratings.skill("ball_security")) / 25)
        if not first:
            chance *= 0.4
        elif self._big_hit(state, tackler):
            chance = bend(state, tackler, Hook.STRIP, chance)
        if carrier.id == state.passer_id and not state.scrambling:
            chance *= 6
        if self.rng.random() < chance:
            state.log.add(state.time, "fumble", player=carrier.id, by=tackler.id, x=carrier.position.x)
            drop_ball(state, carrier, self.rng)

    @staticmethod
    def _big_hit(state: PlayState, tackler: PlayerAgent) -> bool:
        """He has to arrive with some speed."""
        return tackler.velocity.length > 4.0

    def _struggle(self, state: PlayState, carrier: PlayerAgent, dt: float) -> None:
        hold = state.tackle
        hold.progress = max(hold.progress, carrier.position.x)
        first = state.agents[hold.tackler_ids[0]]
        c, t = carrier.effective_ratings, first.effective_ratings
        edge = t.skill("tackling") - c.skill("break_tackle") \
            + 0.12 * (first.player.body.weight - carrier.player.body.weight)
        hold.grip += (110 + 0.8 * edge + 120 * (len(hold.tackler_ids) - 1)) * dt
        if len(hold.tackler_ids) == 1 and self.rng.random() < clamp(0.30 * math.exp(-edge / 25), 0, 1.5) * dt:
            state.disable(first, 0.9, DisabledReason.OFF_BALANCE)
            state.tackle = None
            carrier.shaken += 1
            state.log.add(state.time, "broken_tackle", player=first.id, carrier=carrier.id)
            return
        if hold.grip < 100:
            return
        x = hold.progress
        if carrier.id == state.passer_id and x < state.line:
            self.blocking.credit(state, first, carrier)
            state.log.add(state.time, "sack", rusher=first.id, x=x, y=carrier.position.y)
            state.end("sack")
        else:
            state.log.add(state.time, "tackled", player=first.id, carrier=carrier.id, x=x,
                          y=carrier.position.y, help=len(hold.tackler_ids) - 1)
            state.end("tackled")
