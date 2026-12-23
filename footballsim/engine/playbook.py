"""Pass concepts and defensive calls, and how each one lines up (diagram 8's PlayCall).

Neither side sees the other's call. The defense reacts to the formation, which is public, and
the protection is set from the front, so a blitz comes as a surprise.

+y is the offense's left. X is wide left, H is in the left slot, the tight end is on the right
and Z is wide right.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from functools import lru_cache
from itertools import combinations

from .assignments import (Assignment, Block, Dropback, Handoff, ManCoverage, PassRush, Protection,
                          RunBlock, RunFit, RunPath, Stunt, ZoneCoverage, make_route)
from .geometry import BACK_LINE, FIELD_WIDTH, Vec2

MIDDLE = FIELD_WIDTH / 2
Spots = dict[str, tuple[Vec2, Assignment]]

QB_DEPTH, DROP_DEPTH = -5.0, -7.5
# Offsets from the ball. Tackles start a little deeper.
LINE_SPOTS = {"LT": (-1.1, 3.0), "LG": (-0.8, 1.5), "C": (-0.6, 0.0), "RG": (-0.8, -1.5), "RT": (-1.1, -3.0)}
FRONT_SPOTS = {"RE": (0.6, 4.7), "NT": (0.6, 0.5), "DT": (0.6, -2.0), "LE": (0.6, -4.7)}
SKILL_SPOTS = {"X": (-0.5, 18.0), "H": (-1.0, 9.5), "TE": (-0.9, -5.6), "Z": (-0.5, -18.0),
               "RB": (-5.0, 1.4)}
# (penetrator, looper)
STUNTS = {"tackle_end": ("DT", "LE"), "end_tackle": ("LE", "DT")}


@dataclass(frozen=True)
class Concept:
    """`reads` is the quarterback's order. A back with no route stays in to block."""
    name: str
    routes: dict[str, str]
    reads: tuple[str, ...]
    usage: float            # how often a normal offense calls it
    play_action: bool = False
    quick: bool = False


CONCEPTS = {c.name: c for c in [
    Concept("slant_flat", {"X": "slant", "H": "quick_out", "TE": "stick", "Z": "slant", "RB": "swing"},
            ("X", "H", "Z", "TE", "RB"), 0.18),
    Concept("curl_flat", {"X": "curl", "H": "quick_out", "TE": "stick", "Z": "curl", "RB": "check_down"},
            ("H", "X", "TE", "Z", "RB"), 0.2),
    Concept("smash", {"X": "hitch", "H": "corner", "TE": "seam", "Z": "hitch", "RB": "check_down"},
            ("X", "H", "Z", "RB"), 0.12),
    Concept("mesh", {"X": "dig", "H": "drag", "TE": "drag", "Z": "post", "RB": "swing"},
            ("H", "TE", "X", "RB", "Z"), 0.15),
    Concept("flood", {"X": "post", "H": "deep_over", "TE": "out", "Z": "go", "RB": "check_down"},
            ("TE", "H", "RB", "X", "Z"), 0.1),
    Concept("dagger", {"X": "dig", "H": "seam", "TE": "drag", "Z": "comeback", "RB": "check_down"},
            ("H", "X", "TE", "Z", "RB"), 0.12),
    Concept("four_verts", {"X": "go", "H": "seam", "TE": "seam", "Z": "go", "RB": "check_down"},
            ("H", "TE", "X", "Z", "RB"), 0.08),
    Concept("deep_shot", {"X": "post", "H": "deep_over", "TE": "check_down", "Z": "out_and_up"},
            ("X", "H", "Z", "TE"), 0.05),
    Concept("pa_crossers", {"X": "post", "H": "deep_over", "TE": "drag", "Z": "comeback"},
            ("H", "X", "TE", "Z"), 0.12, play_action=True),
    Concept("pa_flood", {"X": "go", "H": "drag", "TE": "corner", "Z": "comeback"},
            ("TE", "Z", "H", "X"), 0.10, play_action=True),
    Concept("bubble_screen", {"X": "stalk", "H": "bubble", "TE": "stick", "Z": "hitch", "RB": "check_down"},
            ("H", "Z", "TE", "RB"), 0.18, quick=True),
    Concept("swing_screen", {"X": "stalk", "H": "stalk", "TE": "drag", "Z": "go", "RB": "flat_back"},
            ("RB", "TE", "Z"), 0.18, quick=True),
]}


def line_up_offense(concept: Concept, line: float, help_on: str | None = None) -> Spots:
    ball = Vec2(line, MIDDLE)
    at = {id: ball + Vec2(*p) for id, p in {**LINE_SPOTS, **SKILL_SPOTS}.items()}
    pocket = ball + Vec2(DROP_DEPTH, 0)
    front = {id: ball + Vec2(*p) for id, p in FRONT_SPOTS.items()}
    jobs: dict[str, Assignment] = dict(
        Protection(pocket, help_on).assign({id: at[id] for id in LINE_SPOTS}, front))
    for id in SKILL_SPOTS:
        if id in concept.routes:
            jobs[id] = make_route(concept.routes[id], at[id], 1.0 if at[id].y < MIDDLE else -1.0)
        else:
            jobs[id] = Block(None, None, pocket, frozenset(front))
    if concept.play_action:
        # The inside three fire out as they would on a run. The tackles cannot: the ends would
        # be past them before they recovered.
        for id in ("LG", "C", "RG"):
            jobs[id] = replace(jobs[id], fake_run=at[id] + Vec2(1.0, 0))
        jobs["RB"] = replace(jobs["RB"], fake_run=ball + Vec2(-4.2, -0.2))
    spots = {id: (at[id], job) for id, job in jobs.items()}
    spots["QB"] = (ball + Vec2(QB_DEPTH, 0), Dropback(pocket, concept.reads, "RB" if concept.play_action else None,
                                                             concept.quick))
    return spots


# --- defense --------------------------------------------------------------

# zone name: (depth, offset toward the offense's left, half width, deep)
ZONES = {
    "flat_left": (5, 18, 7, False), "flat_right": (5, -18, 7, False),
    # Nobody else is out there, so the curl defender has the flat too.
    "curl_left": (8.5, 13.5, 12, False), "curl_right": (8.5, -13.5, 12, False),
    "hook_left": (10, 5.5, 5, False), "hook_right": (10, -5.5, 5, False),
    "hole": (10, 0, 6, False),
    "half_left": (20, 13, 13, True), "half_right": (20, -13, 13, True),
    "third_left": (19, 18, 9, True), "third_middle": (21, 0, 9, True), "third_right": (19, -18, 9, True),
    "quarter_left": (17, 19, 7, True), "quarter_right": (17, -19, 7, True),
    "quarter_in_left": (16, 7, 7, True), "quarter_in_right": (16, -7, 7, True),
}


@dataclass(frozen=True)
class DefensiveCall:
    """`jobs` maps each back seven defender to a zone, "blitz", or the receiver he covers."""
    name: str
    jobs: dict[str, str]
    usage: float
    shifts: dict[str, tuple[float, float]] = field(default_factory=dict)     # moves from BASE


COVERAGES = {c.name: c for c in [
    DefensiveCall("cover_1", {"CB1": "X", "CB2": "Z", "NB": "H", "SS": "TE", "WLB": "RB",
                              "MLB": "hole", "FS": "third_middle"}, 0.22),
    DefensiveCall("cover_2", {"CB1": "flat_left", "CB2": "flat_right", "NB": "hook_left",
                              "MLB": "hole", "WLB": "hook_right", "FS": "half_left", "SS": "half_right"}, 0.14),
    DefensiveCall("cover_3", {"CB1": "third_left", "CB2": "third_right", "FS": "third_middle",
                              "NB": "curl_left", "SS": "curl_right", "MLB": "hook_left", "WLB": "hook_right"}, 0.32),
    DefensiveCall("quarters", {"CB1": "quarter_left", "CB2": "quarter_right", "FS": "quarter_in_left",
                               "SS": "quarter_in_right", "NB": "curl_left", "MLB": "hole",
                               "WLB": "curl_right"}, 0.14),
    DefensiveCall("cover_1_blitz", {"CB1": "X", "CB2": "Z", "NB": "H", "SS": "TE", "WLB": "RB",
                                    "MLB": "blitz", "FS": "third_middle"}, 0.08),
    DefensiveCall("fire_zone", {"CB1": "third_left", "CB2": "third_right", "FS": "third_middle",
                                "NB": "curl_left", "SS": "curl_right", "MLB": "hole", "WLB": "blitz"}, 0.07,
                  # The line slants away from the blitz and the nickel tucks in, because runs go to
                  # the side the blitz leaves.
                  shifts={"NT": (0.6, 1.5), "DT": (0.6, -1.0), "MLB": (4.5, 2.2), "NB": (4.5, 6.5)}),
    DefensiveCall("cover_0", {"CB1": "X", "CB2": "Z", "NB": "H", "FS": "TE", "WLB": "RB",
                              "MLB": "blitz", "SS": "blitz"}, 0.03),
]}
# Where each man stands before the snap when his job does not move him.
BASE = {"CB1": (6.5, 17.5), "CB2": (6.5, -17.5), "NB": (5.5, 9.0), "MLB": (4.5, 1.0),
        "WLB": (4.5, -3.5), "FS": (13.0, 3.0), "SS": (10.0, -8.0)}
BLITZ_FROM = {"MLB": (3.0, -0.7), "WLB": (3.0, -3.4), "SS": (3.5, -7.0), "NB": (3.5, 7.0)}


# Every gap, from the offense's left to its right, by the linemen on either side of it.
GAPS = {"C_left": (None, "LT"), "B_left": ("LT", "LG"), "A_left": ("LG", "C"), "A_right": ("C", "RG"),
        "B_right": ("RG", "RT"), "C_right": ("RT", "TE"), "D_right": ("TE", None)}


def gap_home(gap: str) -> float:
    spots = {**LINE_SPOTS, **SKILL_SPOTS}
    ys = [spots[id][1] + side * 0.9 for id, side in zip(GAPS[gap], (-1, 1)) if id]
    return sum(ys) / len(ys)


@lru_cache(maxsize=256)
def fit_gaps(men: tuple[tuple[str, float, bool], ...]) -> dict[str, str]:
    """Share the gaps out so everyone goes as short a way as possible. `men` are (id, y, on the line).
    With too few men, the outside gaps go first: a corner or safety can still force those."""
    # best[i] = (cost, fits) using the men seen so far and the first i gaps. Nobody crosses.
    order, gaps = sorted(men, key=lambda m: -m[1]), list(GAPS)
    best: list[tuple[float, dict[str, str]]] = [(0.0, {})]
    for g in gaps:
        best.append((best[-1][0] + (12.0 if g[0] in "AB" else 9.0), best[-1][1]))
    for id, y, on_line in order:
        # A lineman has to have a gap. Anyone else may be left over.
        new = [(best[0][0] + (100.0 if on_line else 0.0), best[0][1])]
        for i, g in enumerate(gaps, 1):
            leave = (12.0 if g[0] in "AB" else 9.0)
            way = abs(y - gap_home(g)) * (1.3 if on_line else 1.0)
            new.append(min((best[i][0] + (100.0 if on_line else 0.0), best[i][1]),
                           (new[i - 1][0] + leave, new[i - 1][1]),
                           (best[i - 1][0] + way, {**best[i - 1][1], id: g}), key=lambda c: c[0]))
        best = new
    return best[-1][1]


def _add_fits(call: DefensiveCall, spots: Spots, ball: Vec2) -> Spots:
    """Give the front and everyone near the box a gap. Deep men and men on receivers stay out."""
    def in_box(id: str) -> bool:
        job = call.jobs.get(id, "blitz")
        return job in ("blitz", "RB", "TE") or job.startswith("quarter_in") or (
            job in ZONES and not ZONES[job][3])
    men = tuple((id, round(spot.y - ball.y, 2), id in FRONT_SPOTS) for id, (spot, _) in spots.items()
                if in_box(id) and abs(spot.y - ball.y) < 10 and spot.x < ball.x + 11)
    for id, gap in fit_gaps(men).items():
        spot, job = spots[id]
        spots[id] = (spot, replace(job, fit=RunFit(gap, GAPS[gap], ball.y + gap_home(gap))))
    return spots


def line_up_defense(call: DefensiveCall, line: float, press: bool = False,
                    stunt: str | None = None) -> Spots:
    ball = Vec2(line, MIDDLE)
    receivers = {id: ball + Vec2(*p) for id, p in SKILL_SPOTS.items()}
    at = {id: ball + Vec2(*call.shifts.get(id, p)) for id, p in FRONT_SPOTS.items()}
    pair = STUNTS[stunt] if stunt else ()
    spots: Spots = {}
    for id, spot in at.items():
        partner = pair[1 - pair.index(id)] if id in pair else None
        spots[id] = (spot, PassRush(spot, 1.0 if spot.y > MIDDLE else -1.0,
                                    at[partner].y if partner else None, Stunt(*pair) if partner else None))
    for id, job in call.jobs.items():
        spot = ball + Vec2(*call.shifts.get(id, BASE[id]))
        spot = Vec2(min(spot.x, BACK_LINE - 3), spot.y)
        if job == "blitz":
            spot = ball + Vec2(*call.shifts.get(id, BLITZ_FROM[id]))
            spots[id] = (spot, PassRush(spot, 1.0 if spot.y > MIDDLE else -1.0))
        elif job in ZONES:
            depth, side, half, deep = ZONES[job]
            # Everything squeezes up against the back of the end zone.
            landmark = Vec2(min(line + depth, BACK_LINE - (3 if deep else 6)), ball.y + side)
            spots[id] = (spot, ZoneCoverage(landmark, half, deep, tuple(receivers)))
        else:
            man = receivers[job]
            inside = 1.0 if man.y < MIDDLE else -1.0
            up = press and job in ("X", "Z", "H")
            if job != "RB":
                spot = Vec2(line + (1.2 if up else BASE[id][0]), man.y + inside * (0.2 if up else 0.6))
            spots[id] = (spot, ManCoverage(job, inside, up))
    return _add_fits(call, spots, ball)


# --- runs -----------------------------------------------------------------

@dataclass(frozen=True)
class RunConcept:
    """`aim` is how far from the ball the hole should be, on the side the run goes."""
    name: str
    aim: float
    pullers: int        # backside linemen who run to the hole
    usage: float


RUNS = {r.name: r for r in [
    RunConcept("inside_zone", 1.0, 0, 0.40),
    RunConcept("outside_zone", 5.0, 0, 0.25),
    RunConcept("power", 2.6, 1, 0.20),
    RunConcept("counter", 3.2, 2, 0.15),
]}


def line_up_run(run: RunConcept, side: float, line: float, defense: dict[str, Vec2]) -> Spots:
    """`side` is +1 for a run to the left, -1 to the right. The blocking is set from where the
    defense stands, which everyone can see."""
    ball = Vec2(line, MIDDLE)
    at = {id: ball + Vec2(*p) for id, p in {**LINE_SPOTS, **SKILL_SPOTS}.items()}
    at["RB"] = ball + Vec2(-5.0, -1.4 * side)       # opposite the run, so he crosses the quarterback
    hole = ball + Vec2(0.5, side * run.aim)
    jobs: dict[str, Assignment] = dict(_block_run(run, side, at, defense, hole))
    jobs["RB"] = RunPath(ball + Vec2(-4.2, 0.1 * side), hole, 0.15 if run.pullers == 2 else 0.0)
    spots = {id: (at[id], job) for id, job in jobs.items()}
    spots["QB"] = (ball + Vec2(QB_DEPTH, 0), Handoff("RB"))
    return spots


def _block_run(run: RunConcept, side: float, at: dict[str, Vec2], defense: dict[str, Vec2],
               hole: Vec2) -> dict[str, RunBlock]:
    line = hole.x - 0.5
    front = sorted((d for d in FRONT_SPOTS), key=lambda d: defense[d].y)
    others = [d for d in defense if d not in FRONT_SPOTS]
    box = sorted((d for d in others if abs(defense[d].y - MIDDLE) < 8.5 and defense[d].x < line + 10.5),
                 key=lambda d: abs(defense[d].y - hole.y) + 0.5 * (defense[d].x - line))
    jobs: dict[str, RunBlock] = {}

    pullers = (["RG", "RT"] if side > 0 else ["LG", "LT"])[:run.pullers]
    if run.pullers == 2:        # counter: the guard kicks out the end, the tackle leads through
        end = max(front, key=lambda d: defense[d].y * side)
        front.remove(end)
        jobs[pullers[0]] = RunBlock(end, hole, kick_out=True)
    if run.pullers:
        lead = box.pop(0) if box else None
        jobs[pullers[-1]] = RunBlock(lead, hole, pull_to=Vec2(line - 1.2, hole.y))

    # Everyone else: men on the line first, with as little crossing as possible.
    rest = sorted((b for b in (*LINE_SPOTS, "TE") if b not in jobs), key=lambda b: at[b].y)
    lean = side * (-0.4 if run.pullers else 0.5)    # zone steps to the run, gap schemes block down
    best = min(combinations(range(len(rest)), len(front)), key=lambda c: sum(
        abs(at[rest[i]].y + lean - defense[d].y) for i, d in zip(c, front)))
    for i, d in zip(best, front):
        jobs[rest[i]] = RunBlock(d, hole)
    doubled: set[str] = set()
    for i, b in enumerate(rest):
        if b in jobs:
            continue
        near = min((j for j in best if front[best.index(j)] not in doubled), key=lambda j: abs(i - j),
                   default=None)
        climb = box.pop(0) if box else None
        if near is not None and abs(i - near) == 1:
            man = front[best.index(near)]
            doubled.add(man)
            jobs[b] = RunBlock(man, hole, climb_id=climb)
        else:
            jobs[b] = RunBlock(climb, hole)

    # Receivers take the man across from them.
    left = [d for d in others if d not in {j.target_id for j in jobs.values()}
            | {j.climb_id for j in jobs.values()}]
    for r in ("X", "H", "Z"):
        man = min(left, key=lambda d: (defense[d] - at[r]).length)
        left.remove(man)
        jobs[r] = RunBlock(man, hole)
    return jobs
