"""Players as they exist outside a play (diagrams 1 and 6)."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Position(Enum):
    QB = "QB"
    WR = "WR"
    CB = "CB"
    OL = "OL"
    RB = "RB"
    TE = "TE"
    LB = "LB"
    S = "S"
    DL = "DL"
    K = "K"
    P = "P"


@dataclass(frozen=True)
class Body:
    """Height and arm length in yards, weight in pounds."""
    height: float = 2.0
    weight: float = 200.0
    arm_length: float = 0.88


SKILLS = frozenset({
    "accuracy", "arm_strength", "release", "catching", "traffic", "jumping", "elusiveness",
    "break_tackle", "press", "man_coverage", "zone_coverage", "tackling", "finesse", "power",
    "pass_block", "run_block", "ball_security", "leg", "kick_accuracy"})
UNTRAINED = 35.0


@dataclass(frozen=True)
class Ratings:
    """0 to 100. `skills` holds the position skills."""
    speed: float
    strength: float
    agility: float
    awareness: float
    stamina: float = 75
    durability: float = 75
    skills: dict[str, float] = field(default_factory=dict)

    def skill(self, name: str) -> float:
        """A skill outside his position, such as a lineman fighting for a catch, is poor."""
        if name not in SKILLS:
            raise KeyError(name)
        return self.skills.get(name, UNTRAINED)


@dataclass(frozen=True)
class QBTendencies:
    """0 to 100, and 50 has no effect."""
    risk_tolerance: int = 50
    hold_ball: int = 50
    scramble_urge: int = 50


@dataclass(frozen=True)
class DefensiveBackTendencies:
    """Also used by linebackers in coverage."""
    gamble: int = 50


@dataclass(frozen=True)
class ReceiverTendencies:
    """`release_habit` is his favorite release; None means he mixes evenly."""
    release_habit: str | None = None


@dataclass(frozen=True)
class OffensiveLineTendencies:
    """Aggression favors short, early sets. Holding when beaten saves sacks but draws flags."""
    aggression: int = 50
    hold_when_beaten: int = 50


@dataclass(frozen=True)
class DefensiveLineTendencies:
    speed_over_power: int = 50


@dataclass(frozen=True)
class RunningBackTendencies:
    """Waiting lets blocks develop but risks being caught. Bouncing outside is feast or famine."""
    wait_for_blocks: int = 50
    bounce_outside: int = 50


PlayerTendencies = RunningBackTendencies | OffensiveLineTendencies | DefensiveLineTendencies | QBTendencies | DefensiveBackTendencies | ReceiverTendencies


@dataclass(frozen=True)
class Player:
    name: str
    position: Position
    ratings: Ratings
    tendencies: PlayerTendencies
    body: Body = Body()
    morale: float = 50.0  # 50 is normal; becomes the Morale class in the management layer
    # The rest is only for the league. The engine never reads it.
    id: int = 0
    age: int = 25
    number: int = 0
    weapon: str | None = None       # a name in weapons.json

    @property
    def seasons(self) -> int:
        """Years in the league. Most players arrive at 22."""
        return max(0, self.age - 22)

    @property
    def short_name(self) -> str:
        """J. Bell. Made-up teams outside a league only have a position for a name."""
        first, _, last = self.name.partition(" ")
        return f"{first[0]}. {last}" if last else self.name


@dataclass
class PlayerCondition:
    """Lasts for a whole game, so it lives outside PlayState."""
    player: Player
    energy: float = 1.0


def make_qb(name="QB", *, speed=62, agility=66, awareness=75, accuracy=78, arm=80,
            elusiveness=58, break_tackle=50,
            tendencies=QBTendencies()) -> Player:
    return Player(name, Position.QB, Ratings(
        speed, 60, agility, awareness, skills={
            "accuracy": accuracy, "arm_strength": arm,
            "elusiveness": elusiveness, "break_tackle": break_tackle, "ball_security": 55,
        }), tendencies, Body(2.08, 220, 0.9))


def make_wr(name="WR", *, speed=85, strength=60, agility=84, awareness=75,
            release=75, catching=80, traffic=70, jumping=80,
            elusiveness=74, break_tackle=55, run_block=48, ball_security=70,
            tendencies=ReceiverTendencies(), body=Body(2.03, 202, 0.89)) -> Player:
    return Player(name, Position.WR, Ratings(speed, strength, agility, awareness, skills={
        "release": release, "catching": catching, "traffic": traffic, "jumping": jumping,
        "elusiveness": elusiveness, "break_tackle": break_tackle,
        "run_block": run_block, "ball_security": ball_security,
    }), tendencies, body)


def make_cb(name="CB", *, speed=85, strength=58, agility=84, awareness=75,
            press=72, man_coverage=78, ball_skills=68, catching=55, jumping=80,
            zone_coverage=74, tackling=64,
            tendencies=DefensiveBackTendencies(), body=Body(1.99, 194, 0.88)) -> Player:
    return Player(name, Position.CB, Ratings(speed, strength, agility, awareness, skills={
        "press": press, "man_coverage": man_coverage, "traffic": ball_skills,
        "catching": catching, "jumping": jumping,
        "zone_coverage": zone_coverage, "tackling": tackling, "finesse": 58, "power": 40,
    }), tendencies, body)


def make_ol(name="OL", *, speed=45, strength=80, agility=60, awareness=74, pass_block=76, run_block=76,
            tendencies=OffensiveLineTendencies(), body=Body(2.14, 312, 0.94)) -> Player:
    return Player(name, Position.OL, Ratings(speed, strength, agility, awareness, skills={
        "pass_block": pass_block, "run_block": run_block,
    }), tendencies, body)


def make_edge(name="EDGE", *, speed=76, strength=74, agility=74, awareness=72,
              finesse=76, power=72, tackling=72, tendencies=DefensiveLineTendencies(58),
              body=Body(2.11, 264, 0.94)) -> Player:
    return Player(name, Position.DL, Ratings(speed, strength, agility, awareness, skills={
        "finesse": finesse, "power": power, "tackling": tackling,
    }), tendencies, body)


def make_dt(name="DT", *, speed=58, strength=82, agility=62, awareness=72,
            finesse=66, power=78, tendencies=DefensiveLineTendencies(38),
            body=Body(2.09, 306, 0.93)) -> Player:
    return make_edge(name, speed=speed, strength=strength, agility=agility, awareness=awareness,
                     finesse=finesse, power=power, tackling=74, tendencies=tendencies, body=body)


def make_rb(name="RB", *, speed=84, strength=68, agility=84, awareness=70, catching=70,
            pass_block=52, elusiveness=80, break_tackle=72,
            ball_security=75, tendencies=RunningBackTendencies(), body=Body(1.94, 213, 0.86)) -> Player:
    return Player(name, Position.RB, Ratings(speed, strength, agility, awareness, skills={
        "release": 60, "catching": catching, "traffic": 60, "jumping": 70, "pass_block": pass_block,
        "run_block": 45, "elusiveness": elusiveness, "break_tackle": break_tackle,
        "ball_security": ball_security,
    }), tendencies, body)


def make_te(name="TE", *, speed=70, strength=74, agility=68, awareness=73, catching=75,
            traffic=76, pass_block=60, run_block=66, body=Body(2.14, 252, 0.93)) -> Player:
    return Player(name, Position.TE, Ratings(speed, strength, agility, awareness, skills={
        "release": 65, "catching": catching, "traffic": traffic, "jumping": 74,
        "pass_block": pass_block, "run_block": run_block, "elusiveness": 55, "break_tackle": 72,
        "ball_security": 70,
    }), ReceiverTendencies(), body)


def make_lb(name="LB", *, speed=74, strength=74, agility=72, awareness=74, man_coverage=62,
            zone_coverage=70, catching=48, tackling=80, finesse=64, power=62,
            tendencies=DefensiveBackTendencies(), body=Body(2.05, 234, 0.91)) -> Player:
    return Player(name, Position.LB, Ratings(speed, strength, agility, awareness, skills={
        "press": 50, "man_coverage": man_coverage, "zone_coverage": zone_coverage, "traffic": 62,
        "catching": catching, "jumping": 74, "tackling": tackling, "finesse": finesse, "power": power,
    }), tendencies, body)


def make_s(name="S", *, speed=82, strength=64, agility=78, awareness=77, man_coverage=68,
           zone_coverage=77, catching=58, tackling=73, tendencies=DefensiveBackTendencies(),
           body=Body(2.0, 205, 0.88)) -> Player:
    return Player(name, Position.S, Ratings(speed, strength, agility, awareness, skills={
        "press": 55, "man_coverage": man_coverage, "zone_coverage": zone_coverage, "traffic": 68,
        "catching": catching, "jumping": 80, "tackling": tackling, "finesse": 60, "power": 48,
    }), tendencies, body)


def make_kicker(name="K", *, leg=76, kick_accuracy=77, position=Position.K, body=Body(1.98, 200, 0.88)) -> Player:
    return Player(name, position, Ratings(62, 50, 62, 70, skills={
        "leg": leg, "kick_accuracy": kick_accuracy, "tackling": 40}), DefensiveBackTendencies(), body)


def make_punter(name="P", *, leg=76, kick_accuracy=75) -> Player:
    return make_kicker(name, leg=leg, kick_accuracy=kick_accuracy, position=Position.P)
