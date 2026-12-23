"""How a coach thinks (diagrams 8 and 9).

He never sees the other side's call. He has the same matchup table every coach could work out from
practice, a guess at what the other coach likes, and a model of what a game state is worth.
"""
from __future__ import annotations

import json
import math
import random
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from ..engine.geometry import clamp
from ..engine.players import Player
from ..engine.playbook import (BASE, CONCEPTS, COVERAGES, FRONT_SPOTS, LINE_SPOTS, RUNS, SKILL_SPOTS)
from ..engine.resolvers.kicking import field_goal_chance
from ..engine.weapons import CATALOG
from .state import GameState

TABLE = Path(__file__).with_name("matchups.json")
CALLS = {**{c: k.usage for c, k in CONCEPTS.items()}, **{r: 0.9 * k.usage for r, k in RUNS.items()}}
BLITZES = ("cover_1_blitz", "fire_zone", "cover_0")
SNAP_TO_SNAP = {"hurry": 16.0, "normal": 38.0, "milk": 39.0}    # seconds that run off between plays
TWO_POINT_CHANCE, EXTRA_POINT = 0.48, 0.95
PUNT_NET = 41.0


# --- the person -----------------------------------------------------------

@dataclass(frozen=True)
class CoachSkill:
    play_calling: int = 60
    clock_skill: int = 60
    adaptability: int = 60


@dataclass(frozen=True)
class CoachPhilosophy:
    """0 is all pass, 1 is all run, and 0.5 has no effect. The same goes for never or always blitzing."""
    run_pass_balance: float = 0.5
    blitz_rate: float = 0.5
    favorite_concepts: tuple[str, ...] = ()


@dataclass(frozen=True)
class CoachPersonality:
    """0 to 100, and 50 has no effect."""
    aggression: int = 50
    composure: int = 50
    stubbornness: int = 50
    creativity: int = 50


@dataclass(frozen=True)
class Coach:
    name: str
    skill: CoachSkill = CoachSkill()
    philosophy: CoachPhilosophy = CoachPhilosophy()
    personality: CoachPersonality = CoachPersonality()


def make_coach(name: str, rng: random.Random) -> Coach:
    roll = lambda middle, spread: int(clamp(rng.gauss(middle, spread), 5, 95))
    return Coach(name, CoachSkill(roll(60, 14), roll(60, 14), roll(60, 14)),
                 CoachPhilosophy(clamp(rng.gauss(0.5, 0.12), 0.1, 0.9), clamp(rng.gauss(0.5, 0.15), 0.1, 0.9),
                                 tuple(rng.sample(list(CONCEPTS), 2))),
                 CoachPersonality(*(roll(50, 16) for _ in range(4))))


# --- what a state is worth ------------------------------------------------

_SPOTS = (0, 5, 10, 20, 35, 50, 65, 80, 90, 95, 100)
_POINTS = (-1.3, -0.6, -0.2, 0.5, 1.4, 2.2, 3.1, 4.2, 5.0, 5.6, 6.3)


def spot_value(ball_on: float) -> float:
    """Expected points for first and ten here."""
    i = min(max(bisect_right(_SPOTS, ball_on) - 1, 0), len(_SPOTS) - 2)
    share = (ball_on - _SPOTS[i]) / (_SPOTS[i + 1] - _SPOTS[i])
    return _POINTS[i] + share * (_POINTS[i + 1] - _POINTS[i])


def expected_points(s: GameState) -> float:
    if s.phase == "kickoff":
        return -spot_value(30.0)
    if s.phase == "try":
        return EXTRA_POINT
    here = spot_value(s.ball_on)
    if s.down == 1:
        return here - 0.05 * (s.distance - 10 if s.distance > 10 else 0)
    if s.down == 2:
        return here - 0.05 - 0.055 * min(s.distance, 20)
    if s.down == 3:
        return here - 0.45 - 0.095 * min(s.distance, 16)
    kick = field_goal_chance(117 - s.ball_on)
    punt = -spot_value(max(12.0, 100 - s.ball_on - PUNT_NET))
    return max(3 * kick - spot_value(30.0) * kick + (1 - kick) * -spot_value(107 - s.ball_on), punt) - 0.1


def _normal(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


class WinModel:
    """Chance to win, from the score, the time and the field position."""

    def win_chance(self, s: GameState, team: int) -> float:
        lead = s.score[team] - s.score[1 - team]
        t = s.seconds_left if s.quarter < 5 else s.clock * 0.5
        if s.phase == "over" or t <= 0:
            return 1.0 if lead > 0 else 0.0 if lead < 0 else 0.5
        # Field position is worth less when there is no time to use it.
        ep = expected_points(s) * min(1.0, t / 100.0)
        margin = lead + (ep if team == s.offense else -ep)
        return _normal(margin / (13.0 * math.sqrt(t / 3600.0) + 0.6))


# --- matchups and guesses -------------------------------------------------

class MatchupTable:
    """What each call tends to do against each coverage, between average teams. Made by
    `python -m footballsim matchups`, which plays them out."""

    def __init__(self, path: Path = TABLE):
        self.cells = json.loads(path.read_text())

    @staticmethod
    @lru_cache(maxsize=1)
    def load() -> MatchupTable:
        return MatchupTable()


def bucket(s: GameState) -> str:
    """Situations in which coaches call much the same things."""
    if s.half_left < 120 and s.quarter in (2, 4) and s.lead <= 0:
        return "hurry"
    if s.down >= 3:
        return "third_long" if s.distance > 6 else "third_medium" if s.distance > 2 else "short"
    if s.distance <= 2:
        return "short"
    return "second_long" if s.down == 2 and s.distance > 7 else "early"


# How much more a run is worth guessing than usual, before anyone has seen this coach.
RUN_LEAN = {"hurry": 0.15, "third_long": 0.12, "third_medium": 0.45, "short": 2.0, "second_long": 1.5, "early": 2.6}


class OpponentModel:
    """What he expects from the other coach. Starts from what most coaches do."""

    def __init__(self, book: dict[str, float], weight: float):
        self.book, self.weight = book, weight       # weight: imagined earlier calls
        self.seen: dict[str, Counter] = defaultdict(Counter)

    def predict(self, situation: str) -> dict[str, float]:
        prior = {c: u * (RUN_LEAN[situation] if c in RUNS else 1.0) for c, u in self.book.items()}
        scale, seen = self.weight / sum(prior.values()), self.seen[situation]
        total = self.weight + sum(seen.values())
        return {c: (p * scale + seen[c]) / total for c, p in prior.items()}

    def update(self, situation: str, call: str) -> None:
        self.seen[situation][call] += 1


class PlayEvaluator:
    def __init__(self, table: MatchupTable | None = None):
        self.table = table or MatchupTable.load()
        self.wins = WinModel()

    def grid(self, s: GameState, pace: float) -> dict[str, dict[str, float]]:
        """Every call against every coverage, in points for the offense compared with standing still."""
        me = s.offense
        worth = lambda t: self.wins.win_chance(t, me)
        base = worth(s)
        per_point = max(1e-4, (worth(s.add_points(me, 1)) - worth(s.add_points(1 - me, 1))) / 2)
        clock = lambda t, used: t.but(clock=max(0.0, t.clock - used))
        after: dict[int, float] = {}

        def gain(yards: float) -> float:
            k = round(yards)
            if k not in after:
                spot = s.ball_on + k
                if spot >= 100:
                    after[k] = worth(clock(s.add_points(me, 7).but(phase="kickoff"), 6))
                elif spot <= 0:
                    after[k] = worth(clock(s.add_points(1 - me, 2).but(phase="kickoff"), 6))
                else:
                    after[k] = worth(clock(self._down(s, spot), 6 + pace))
            return after[k]

        stopped = worth(clock(self._down(s, s.ball_on), 6))
        grid = {}
        for call, row in self.table.cells.items():
            grid[call] = {}
            for coverage, c in row.items():
                lost = worth(clock(s.first_down(1 - me, 100 - min(99.0, s.ball_on + c["lost_at"])), 6))
                rest = sum(map(gain, c["yards"])) / len(c["yards"])
                value = c["stopped"] * stopped + c["lost"] * lost + (1 - c["stopped"] - c["lost"]) * rest
                grid[call][coverage] = (value - base) / per_point
        return grid

    @staticmethod
    def _down(s: GameState, spot: float) -> GameState:
        gained = spot - s.ball_on
        if gained >= s.distance:
            return s.first_down(s.offense, spot)
        if s.down == 4:
            return s.first_down(1 - s.offense, 100 - spot)
        return s.but(down=s.down + 1, distance=s.distance - gained, ball_on=spot)


# --- the coach at work ----------------------------------------------------

@dataclass(frozen=True)
class OffensiveCall:
    kind: str                   # pass, run, punt, field_goal, kneel
    name: str = ""
    side: float = 1.0           # +1 runs left
    help_on: str | None = None
    tempo: str = "normal"


@dataclass(frozen=True)
class DefenseCall:
    coverage: str
    press: bool = False
    stunt: str | None = None


def weigh(likes: dict[str, float], worth: dict[str, float]) -> dict[str, float]:
    """Chances for a choice: how much he likes each call, times e to the power of what it is worth to him. Measured
    from the best one, because in the last seconds the worths run into the thousands, and then all of them would
    become zero, or too big to count."""
    best = max((worth[c] for c, like in likes.items() if like > 0), default=0.0)
    return {c: like * math.exp(max(-700.0, worth[c] - best)) if like > 0 else 0.0 for c, like in likes.items()}


class CoachAI:
    """Runs one game, thinking as his coach."""
    TOUCH = 0.55            # points of value that make a call about three times as likely

    def __init__(self, coach: Coach, rng: random.Random, evaluator: PlayEvaluator, leg: float = 76,
                 accuracy: float = 77):
        self.coach, self.rng, self.evaluator = coach, rng, evaluator
        self.leg, self.accuracy = leg, accuracy
        self.against: dict[str, dict[str, float]] = {"offense": {}, "defense": {}}     # call -> how much more he likes it
        self.double: str | None = None      # a lineman he always sends help against
        self.stunts = 0.2
        # A flexible coach trusts what he has seen today sooner.
        weight = 26 - 0.2 * coach.skill.adaptability + 0.15 * (coach.personality.stubbornness - 50)
        self.their_offense = OpponentModel(CALLS, max(5.0, weight))
        self.their_defense = OpponentModel({c: k.usage for c, k in COVERAGES.items()}, max(5.0, weight))

    def plan_for_weapons(self, opponent: dict[str, Player]) -> None:
        """Everyone knows who has a Weapon. weapons.json says how to answer each."""
        for spot in (*FRONT_SPOTS, *BASE, "QB", *SKILL_SPOTS, *LINE_SPOTS):
            man = opponent.get(spot)
            if man is None or man.weapon is None:
                continue
            answers = CATALOG.get(man.weapon).answers
            for side in ("offense", "defense"):
                for call, k in answers.get(side, {}).items():
                    self.against[side][call] = self.against[side].get(call, 1.0) * k
            if answers.get("double") and spot in FRONT_SPOTS:
                self.double = spot
            self.stunts = max(self.stunts, answers.get("stunt", 0.0))

    def adjust(self, s: GameState, call: str, mine: DefenseCall) -> DefenseCall:
        """A Puppet Master has told him the play. This is the one place a coach knows the other side's
        call (design rule 8), and he gets one change."""
        grid = self.evaluator.grid(s, SNAP_TO_SNAP["normal"])[call]
        # Any good answer will do. Always the same one would be easy to see coming.
        good = {c: COVERAGES[c].usage for c, v in grid.items() if grid[mine.coverage] - v > 0.15}
        if not good:
            return mine
        better = weigh(good, {c: -grid[c] / 0.6 for c in good})
        return DefenseCall(self.rng.choices(list(better), list(better.values()))[0], mine.press, mine.stunt)

    # --- offense ----------------------------------------------------------

    def call_offense(self, s: GameState) -> OffensiveCall:
        tempo = self.tempo(s)
        if self._can_kneel(s):
            return OffensiveCall("kneel", tempo="milk")
        if last := self._last_seconds(s):
            return last
        if s.down == 4 and s.phase == "play" and (kick := self._fourth_down(s)):
            return kick
        return self._pick_play(s, tempo)

    def _pick_play(self, s: GameState, tempo: str) -> OffensiveCall:
        guess = self.their_defense.predict(bucket(s))
        grid = self.evaluator.grid(s, SNAP_TO_SNAP[tempo])
        lean = 2 ** (4 * (self.coach.philosophy.run_pass_balance - 0.5))
        lean *= RUN_LEAN[bucket(s)]
        likes, worth = {}, {}
        for call, usage in CALLS.items():
            value = sum(guess[c] * v for c, v in grid[call].items())
            # Behind with seconds left, a run that stays in bounds ends the game.
            late = s.quarter >= 4 and s.lead < 0 and s.clock < 45 and s.phase == "play"
            like = usage * (0.0 if late and call in RUNS else lean if call in RUNS else 1.0)
            if call in self.coach.philosophy.favorite_concepts:
                like *= 1.6
            like *= self.against["offense"].get(call, 1.0)
            likes[call], worth[call] = like, self._judge(s, value) / self._touch()
        scores = weigh(likes, worth)
        name = self.rng.choices(list(scores), list(scores.values()))[0]
        return OffensiveCall("run" if name in RUNS else "pass", name, self.rng.choice((1.0, -1.0)),
                             self._help(name), tempo)

    def _help(self, name: str) -> str | None:
        """Which rusher gets two men."""
        if name not in CONCEPTS:
            return None
        chance = 0.9 if self.double else 0.15
        return (self.double or "RE") if self.rng.random() < chance else None

    def _judge(self, s: GameState, value: float) -> float:
        """What he thinks it is worth: skill makes him less wrong, composure keeps him so late on."""
        error = 0.011 * (100 - self.coach.skill.play_calling)
        if s.quarter >= 4 and s.clock < 300:
            error *= 1 + 0.01 * (100 - self.coach.personality.composure)
        return clamp(value + self.rng.gauss(0, error), -8, 8)

    def _touch(self) -> float:
        return self.TOUCH * (1 + 0.006 * (self.coach.personality.creativity - 50))

    # --- fourth down and the clock ----------------------------------------

    def _fourth_down(self, s: GameState) -> OffensiveCall | None:
        """Compare going, kicking and punting by win chance. None means go."""
        wins, me = self.evaluator.wins.win_chance, s.offense
        later = s.but(clock=max(0.0, s.clock - 6), running=False)
        make = self.kick_chance(s)
        chances = {"go": self._go_chance(s, later)}
        if make > 0.02:
            good = later.add_points(me, 3).but(phase="kickoff")
            miss = later.first_down(1 - me, max(20.0, 107 - s.ball_on))
            chances["field_goal"] = make * wins(good, me) + (1 - make) * wins(miss, me)
        # Punting while behind with no time left only looks better in the model.
        desperate = s.quarter == 4 and s.lead < 0 and s.clock < 150 or s.quarter == 5 and s.lead < 0
        if s.ball_on < 70 and not desperate:
            back = 100 - s.ball_on - PUNT_NET
            chances["punt"] = wins(later.first_down(1 - me, max(13.0, back)), me)
        # Most coaches would rather be wrong by kicking.
        chances["go"] -= 0.034 - 0.0004 * (self.coach.personality.aggression - 50)
        error = 0.00022 * (100 - self.coach.skill.clock_skill)
        best = max(chances, key=lambda c: chances[c] + self.rng.gauss(0, error))
        return None if best == "go" else OffensiveCall(best)

    def _go_chance(self, s: GameState, later: GameState) -> float:
        wins, me = self.evaluator.wins.win_chance, s.offense
        table = self.evaluator.table.cells
        best = 0.0
        for call in ("curl_flat", "slant_flat", "dagger", "inside_zone", "power"):
            hit = 0.0
            for coverage, p in self.their_defense.predict(bucket(s)).items():
                c = table[call][coverage]
                made = sum(y >= s.distance for y in c["yards"]) / len(c["yards"])
                hit += p * made * (1 - c["stopped"] - c["lost"])
            best = max(best, hit)
        # Defenses sit on the sticks on fourth down, and the longer it is the easier that gets.
        best *= clamp(0.95 - 0.025 * s.distance, 0.4, 0.95)
        gain = s.distance + 3
        good = later.add_points(me, 7).but(phase="kickoff") if s.ball_on + s.distance >= 100 else \
            later.first_down(me, min(99.0, s.ball_on + gain))
        return best * wins(good, me) + (1 - best) * wins(later.first_down(1 - me, 100 - s.ball_on), me)

    def kick_chance(self, s: GameState) -> float:
        return field_goal_chance(100 - s.ball_on + 17, self.leg, self.accuracy)

    def _last_seconds(self, s: GameState) -> OffensiveCall | None:
        """The last play of a half: take the points if they help."""
        if s.quarter not in (2, 4, 5) or s.clock > 9 or s.phase != "play":
            return None
        helps = s.quarter == 2 or -3 <= s.lead <= 0
        if helps and self.kick_chance(s) > 0.2:
            return OffensiveCall("field_goal")
        if s.down == 4:
            return None         # kneeling now would hand them the ball
        if s.quarter == 2 and s.ball_on < 45 or s.quarter != 2 and s.lead > 0:
            return OffensiveCall("kneel")
        return None

    def _can_kneel(self, s: GameState) -> bool:
        if s.phase != "play" or s.quarter < 4 or s.lead <= 0:
            return False
        stops = s.timeouts[s.defense]
        return s.clock < 42 * max(0, 4 - s.down - stops) + 4 * (4 - s.down)

    def tempo(self, s: GameState) -> str:
        if s.quarter == 2 and s.clock < 110 and s.ball_on > 20:
            return "hurry"
        if s.quarter >= 4:
            if s.lead < 0 and s.clock < 150 + 45 * min(8, -s.lead - 1):
                return "hurry"
            if s.lead == 0 and s.clock < 110:
                return "hurry"
            if s.lead > 0 and s.clock < 420:
                return "milk"
        return "normal"

    def use_timeout(self, s: GameState, team: int) -> bool:
        """After a play, with the clock running."""
        if not s.running or s.timeouts[team] == 0 or s.quarter not in (2, 4, 5):
            return False
        sharp = self.rng.random() < 0.6 + 0.004 * self.coach.skill.clock_skill
        if team == s.offense:
            behind = s.quarter == 2 or s.lead <= 0
            soon = self._last_seconds(s)
            return sharp and behind and 3 < s.clock < 50 and s.ball_on > 35 and not (soon and soon.kind == "kneel")
        return sharp and s.quarter >= 4 and 0 < s.lead <= 16 and s.clock < 170

    # --- defense ----------------------------------------------------------

    def call_defense(self, s: GameState) -> DefenseCall:
        guess = self.their_offense.predict(bucket(s))
        grid = self.evaluator.grid(s, SNAP_TO_SNAP["normal"])
        likes, worth = {}, {}
        for coverage, call in COVERAGES.items():
            value = -sum(p * grid[c][coverage] for c, p in guess.items())
            like = call.usage
            if coverage in BLITZES:
                like *= 2 ** (4 * (self.coach.philosophy.blitz_rate - 0.5)
                              + 0.012 * (self.coach.personality.aggression - 50))
            like *= self.against["defense"].get(coverage, 1.0)
            likes[coverage], worth[coverage] = like, self._judge(s, value) / self._touch()
        scores = weigh(likes, worth)
        name = self.rng.choices(list(scores), list(scores.values()))[0]
        stunt = self.rng.choice(("tackle_end", "end_tackle")) if self.rng.random() < self.stunts else None
        return DefenseCall(name, self.rng.random() < 0.35, stunt)

    # --- everything else --------------------------------------------------

    def choose_penalty(self, accept: GameState, decline: GameState, team: int) -> bool:
        wins = self.evaluator.wins.win_chance
        return wins(accept, team) > wins(decline, team)

    def go_for_two(self, s: GameState) -> bool:
        """`s` already has the touchdown but not the try."""
        if s.quarter < 4 or (s.quarter == 4 and s.clock > 600):
            return False
        return s.lead in (-10, -5, -2, 1, 5)

    def onside(self, s: GameState) -> bool:
        if s.quarter != 4 or s.lead >= 0:
            return False
        return s.clock < 60 + 65 * (-s.lead > 8) + 60 * (-s.lead > 16) + (50 if s.timeouts[s.offense] == 0 else 0)
