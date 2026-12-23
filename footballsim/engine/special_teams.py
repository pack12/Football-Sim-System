"""How the kicking units line up. Ids start with K for the kicking team and R for the other one,
because these units mix men from offense and defense."""
from __future__ import annotations

from .actions import KickKind
from .assignments import Block, CoverLane, Kick, PassRush, Protection, ReturnMan, ReturnWall
from .geometry import FIELD_WIDTH, GOAL_LINE, Vec2, clamp
from .playbook import MIDDLE, Spots

KICKOFF_FROM = 35.0
ONSIDE_CARRY = 12.0
FIELD_GOAL_DEPTH = 7.5
KICK_OPERATION = 1.3        # snap, hold and kick
PUNT_OPERATION = 2.05


def field_goal_units(line: float) -> tuple[Spots, Spots]:
    ball = Vec2(line, MIDDLE)
    spot = ball - Vec2(FIELD_GOAL_DEPTH, 0)
    # Shoulder to shoulder: there is no gap to run through, only men to push back.
    wall = {f"K{i + 1}": ball + Vec2(-0.6 - 0.12 * abs(i - 4), (i - 4) * 1.05) for i in range(9)}
    rush = {f"R{i + 1}": ball + Vec2(0.6, (i - 3.5) * 1.15) for i in range(8)}
    blocks = Protection(spot).assign(wall, rush)
    kicking: Spots = {id: (wall[id], blocks[id]) for id in wall}
    kicking["K10"] = (spot + Vec2(0.4, 1.0), Block(None, None, spot, frozenset()))      # the holder
    kicking["K"] = (spot, Kick(KickKind.FIELD_GOAL, Vec2(110, MIDDLE), KICK_OPERATION))
    other: Spots = {id: (p, PassRush(p, 1.0 if p.y > MIDDLE else -1.0)) for id, p in rush.items()}
    for id, y in (("R9", 9.0), ("R10", -9.0), ("R11", 0.0)):
        other[id] = (Vec2(min(line + 5, 108), MIDDLE + y), ReturnWall(MIDDLE + y))
    return kicking, other


def punt_units(line: float, target: Vec2) -> tuple[Spots, Spots]:
    ball = Vec2(line, MIDDLE)
    deep = max(line - 14.0, -8.5)
    spot = Vec2(deep, MIDDLE)
    wall = {f"K{i + 1}": ball + Vec2(-0.8 - 0.2 * abs(i - 3), (i - 3) * 1.6) for i in range(7)}
    rush = {f"R{i + 1}": ball + Vec2(0.7, (i - 2.5) * 1.8) for i in range(6)}
    blocks = Protection(spot + Vec2(4, 0)).assign(wall, rush)
    kicking: Spots = {id: (wall[id], blocks[id]) for id in wall}
    kicking["K8"] = (ball + Vec2(-6.0, 1.5), Block(None, None, spot + Vec2(3, 0), frozenset(rush)))
    for id, y in (("K9", 21.0), ("K10", -21.0)):        # the gunners go at the snap
        kicking[id] = (ball + Vec2(-0.5, y), CoverLane(MIDDLE + 0.6 * y, jammed=True))
    kicking["K"] = (spot, Kick(KickKind.PUNT, target, PUNT_OPERATION))
    other: Spots = {id: (p, PassRush(p, 1.0 if p.y > MIDDLE else -1.0)) for id, p in rush.items()}
    for id, y in (("R7", 19.5), ("R8", -19.5), ("R9", 6.0), ("R10", -6.0)):
        other[id] = (Vec2(line + 7, MIDDLE + y), ReturnWall(MIDDLE + y))
    other["R11"] = (Vec2(clamp(line + 43, 0, GOAL_LINE - 9), MIDDLE), ReturnMan())
    return kicking, other


def kickoff_units(target: Vec2) -> tuple[Spots, Spots]:
    kicking: Spots = {f"K{i + 1}": (Vec2(60.0, y), CoverLane(y, wait=True))
                      for i in range(10) for y in [4 + i * (FIELD_WIDTH - 8) / 9]}
    kicking["K"] = (Vec2(KICKOFF_FROM, MIDDLE), Kick(KickKind.KICKOFF, target, 0.2))
    other: Spots = {f"R{i + 1}": (Vec2(65.0 if i % 4 else 69.0, y), ReturnWall(y, wait=True))
                    for i in range(9) for y in [6 + i * (FIELD_WIDTH - 12) / 8]}
    other["R10"] = (Vec2(94, MIDDLE - 9), ReturnMan())
    other["R11"] = (Vec2(94, MIDDLE + 9), ReturnMan())
    return kicking, other


def onside_units(side: float) -> tuple[Spots, Spots]:
    """A declared onside kick, toward one side."""
    kicking: Spots = {f"K{i + 1}": (Vec2(KICKOFF_FROM - 0.5, MIDDLE + side * (4 + i * 2.2 if i < 7 else -4 * (i - 6))),
                                    CoverLane(MIDDLE + side * 12)) for i in range(10)}
    kicking["K"] = (Vec2(KICKOFF_FROM, MIDDLE), Kick(
        KickKind.ONSIDE, Vec2(KICKOFF_FROM + ONSIDE_CARRY, MIDDLE + side * 11), 0.2))
    other: Spots = {f"R{i + 1}": (Vec2(KICKOFF_FROM + (13.5 if i < 6 else 17 if i < 9 else 25),
                                       MIDDLE + side * ([2, 6, 10, 14, 18, -8, 5, 11, 17, 8, -10][i])),
                                  ReturnWall(MIDDLE, wait=True)) for i in range(11)}
    return kicking, other
