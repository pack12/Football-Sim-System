"""Decisions (diagram 4). A brain reads a PlayerView and returns an Action, nothing else.

Each brain lives for one play and may keep private notes, such as the release it chose.
It knows its own ratings and assignment but is never handed a PlayerAgent.
"""
from ..assignments import (Assignment, Block, CoverLane, Dropback, Handoff, Kick, ManCoverage, PassRush,
                           Pursuit, ReturnMan, ReturnWall, Route, RunBlock, RunPath, ZoneCoverage)
from .base import Brain
from .carrier import BackBrain, CarrierBrain
from .coverage import ManCoverageBrain, ZoneCoverageBrain
from .line import PassBlockBrain, PassRushBrain, RunBlockBrain
from .quarterback import HandoffBrain, QBBrain
from .receiver import ReceiverBrain
from .special import CoverBrain, KickerBrain, PursuitBrain, ReturnerBrain, WallBrain

KINDS = {Route: ReceiverBrain, ManCoverage: ManCoverageBrain, ZoneCoverage: ZoneCoverageBrain,
         Dropback: QBBrain, Block: PassBlockBrain, PassRush: PassRushBrain,
         Handoff: HandoffBrain, RunPath: BackBrain, RunBlock: RunBlockBrain,
         Kick: KickerBrain, CoverLane: CoverBrain, ReturnMan: ReturnerBrain, ReturnWall: WallBrain,
         Pursuit: PursuitBrain}


def make_brain(assignment: Assignment, id, ratings, tendencies, rng, memory) -> Brain:
    return KINDS[type(assignment)](id, ratings, tendencies, assignment, rng, memory)


def carrier_brain(old: Brain) -> CarrierBrain:
    """The same player, now running with the ball."""
    brain = CarrierBrain(old.id, old.ratings, old.tendencies, old.assignment, old.rng, old.memory)
    brain.player = old.player
    return brain
