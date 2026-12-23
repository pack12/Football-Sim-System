"""The yardstick. Every metric is a ratio of two totals, so it gets an honest margin of error:
games, not plays, are what is independent."""
from __future__ import annotations

from collections.abc import Callable
from math import sqrt

from .records import GameRecord, Snap

THROWN = ("pass",)
DROPBACK = ("pass", "sack", "scramble")
SCRIMMAGE = ("pass", "sack", "scramble", "run")
Metric = Callable[[GameRecord], tuple[float, float]]


def per_team(f: Callable[[GameRecord], float]) -> Metric:
    return lambda g: (f(g), 2)


def among(which: Callable[[Snap], bool], what: Callable[[Snap], float]) -> Metric:
    """The average of `what` over the snaps that qualify."""
    def total(g: GameRecord) -> tuple[float, float]:
        found = [s for s in g.snaps if which(s)]
        return sum(what(s) for s in found), len(found)
    return total


def drives(what: Callable, which: Callable = lambda d: d.result != "half") -> Metric:
    def total(g: GameRecord) -> tuple[float, float]:
        found = [d for d in g.drives if which(d)]
        return sum(what(d) for d in found), len(found)
    return total


def listed(name: str) -> Metric:
    return lambda g: (sum(getattr(g, name)), len(getattr(g, name)))


def neutral(s: Snap) -> bool:
    """The score and the clock are not yet telling anyone what to call."""
    return s.quarter <= 3 and abs(s.lead) <= 10 and s.half_left > 120


def is_pass(s: Snap) -> bool:
    return s.kind in DROPBACK


def depth(low: float, high: float) -> Callable[[Snap], bool]:
    return lambda s: s.kind in THROWN and s.air is not None and low <= s.air < high


def third(low: float, high: float) -> Callable[[Snap], bool]:
    return lambda s: s.kind in SCRIMMAGE and s.down == 3 and low <= s.distance <= high


thrown = lambda s: s.kind in THROWN
caught = lambda s: s.kind in THROWN and s.complete
ran = lambda s: s.kind == "run"
aimed = lambda s: s.kind in THROWN and s.air is not None

# name: (metric, how many decimals to show, show as a percentage)
METRICS: dict[str, dict[str, tuple[Metric, int, bool]]] = {
    "Scoring and pace": {
        "points per team": (per_team(lambda g: sum(g.score)), 1, False),
        "plays per team": (per_team(lambda g: sum(s.kind in SCRIMMAGE for s in g.snaps)), 1, False),
        "drives per team": (per_team(lambda g: len(g.drives)), 1, False),
        "yards per play": (among(lambda s: s.kind in SCRIMMAGE, lambda s: s.yards), 2, False),
        "drive starts at own": (drives(lambda d: d.start, lambda d: True), 1, False),
        "drives: touchdown": (drives(lambda d: d.result == "touchdown"), 1, True),
        "drives: field goal": (drives(lambda d: d.result == "field_goal"), 1, True),
        "drives: punt": (drives(lambda d: d.result == "punt"), 1, True),
        "drives: turnover": (drives(lambda d: d.result == "turnover"), 1, True),
        "drives: downs": (drives(lambda d: d.result == "downs"), 1, True),
        "red zone trips scoring a touchdown": (
            drives(lambda d: d.result == "touchdown", lambda d: d.red_zone and d.result != "half"), 1, True),
    },
    "Passing": {
        "completions": (among(thrown, lambda s: s.complete), 1, True),
        "yards per attempt": (among(thrown, lambda s: s.yards), 2, False),
        "yards per completion": (among(caught, lambda s: s.yards), 1, False),
        "aimed downfield": (among(aimed, lambda s: s.air), 1, False),
        "after the catch": (among(lambda s: caught(s) and s.air is not None, lambda s: s.yards - s.air), 1, False),
        "interceptions": (among(thrown, lambda s: s.intercepted), 2, True),
        "sacks per dropback": (among(is_pass, lambda s: s.kind == "sack"), 1, True),
        "yards lost per sack": (among(lambda s: s.kind == "sack", lambda s: -s.yards), 1, False),
        "scrambles per dropback": (among(is_pass, lambda s: s.kind == "scramble"), 1, True),
        "gains of 20 or more": (among(thrown, lambda s: s.yards >= 20), 1, True),
        "gains of 40 or more": (among(thrown, lambda s: s.yards >= 40), 1, True),
        "thrown behind the line": (among(aimed, lambda s: s.air < 0), 1, True),
        "thrown 0 to 9": (among(aimed, lambda s: 0 <= s.air < 10), 1, True),
        "thrown 10 to 19": (among(aimed, lambda s: 10 <= s.air < 20), 1, True),
        "thrown 20 or more": (among(aimed, lambda s: s.air >= 20), 1, True),
        "caught, 0 to 9": (among(depth(0, 10), lambda s: s.complete), 1, True),
        "caught, 10 to 19": (among(depth(10, 20), lambda s: s.complete), 1, True),
        "caught, 20 or more": (among(depth(20, 99), lambda s: s.complete), 1, True),
    },
    "Running": {
        "yards per carry": (among(ran, lambda s: s.yards), 2, False),
        "stopped for nothing": (among(ran, lambda s: round(s.yards) <= 0), 1, True),
        "gains of 4 or more": (among(ran, lambda s: round(s.yards) >= 4), 1, True),
        "gains of 10 or more ": (among(ran, lambda s: round(s.yards) >= 10), 1, True),
        "gains of 20 or more ": (among(ran, lambda s: round(s.yards) >= 20), 1, True),
        "fumbles lost per team": (per_team(lambda g: sum(s.fumble_lost for s in g.snaps)), 2, False),
    },
    "Downs and choices": {
        "third downs made": (among(third(0, 99), lambda s: s.first_down), 1, True),
        "third and 1 to 3": (among(third(0, 3.5), lambda s: s.first_down), 1, True),
        "third and 4 to 6": (among(third(3.5, 6.5), lambda s: s.first_down), 1, True),
        "third and 7 or more": (among(third(6.5, 99), lambda s: s.first_down), 1, True),
        "third down distance": (among(third(0, 99), lambda s: s.distance), 1, False),
        "passes on first down": (among(lambda s: s.kind in SCRIMMAGE and s.down == 1 and neutral(s), is_pass), 1, True),
        "passes on second down": (among(lambda s: s.kind in SCRIMMAGE and s.down == 2 and neutral(s), is_pass), 1, True),
        "passes on third down": (among(lambda s: s.kind in SCRIMMAGE and s.down == 3 and neutral(s), is_pass), 1, True),
        "goes for it on fourth": (among(lambda s: s.down == 4 and s.kind in (*SCRIMMAGE, "punt", "field_goal"),
                                        lambda s: s.kind in SCRIMMAGE), 1, True),
        "fourth downs made": (among(lambda s: s.kind in SCRIMMAGE and s.down == 4, lambda s: s.first_down), 1, True),
    },
    "Kicks and penalties": {
        "punts per team": (per_team(lambda g: sum(s.kind == "punt" for s in g.snaps)), 1, False),
        "punt net yards": (listed("punt_nets"), 1, False),
        "field goals tried per team": (per_team(lambda g: sum(s.kind == "field_goal" for s in g.snaps)), 1, False),
        "field goals under 40": (among(lambda s: s.kind == "field_goal" and s.ball_on > 77.5, lambda s: s.good), 1, True),
        "field goals 40 to 49": (among(lambda s: s.kind == "field_goal" and 67.5 < s.ball_on <= 77.5, lambda s: s.good), 1, True),
        "field goals 50 or more": (among(lambda s: s.kind == "field_goal" and s.ball_on <= 67.5, lambda s: s.good), 1, True),
        "drive start after a kickoff": (drives(lambda d: d.start, lambda d: d.after_kickoff), 1, False),
        "kickoff touchbacks": (lambda g: (g.touchbacks, g.kickoffs), 1, True),
        "yards per kick return": (listed("kick_returns"), 1, False),
        "penalties per team": (per_team(lambda g: len(g.fouls)), 1, False),
        **{f"{kind.replace('_', ' ')} per team": (per_team(lambda g, kind=kind: g.fouls.count(kind)), 2, False)
           for kind in ("holding", "false_start", "offside", "illegal_contact", "pass_interference", "face_mask",
                        "roughing_passer", "other")},
    },
}


def measure(games: list[GameRecord]) -> dict[str, tuple[float, float]]:
    """Each metric's value and standard error."""
    out = {}
    for group in METRICS.values():
        for name, (metric, _, percent) in group.items():
            pairs = [metric(g) for g in games]
            top, bottom = sum(a for a, _ in pairs), sum(b for _, b in pairs)
            if not bottom:
                out[name] = (float("nan"), float("nan"))
                continue
            value = top / bottom
            error = sqrt(sum((a - value * b) ** 2 for a, b in pairs)) / bottom
            k = 100 if percent else 1
            out[name] = (k * value, k * error)
    return out


def compare(real: dict, sim: dict, only_off: bool = False) -> str:
    """A table. The last column is the gap as a share of the real value, starred when it is bigger
    than chance explains."""
    lines = [f"{'':<38}{'NFL':>9}{'sim':>9}{'+/-':>7}{'gap':>8}"]
    for title, group in METRICS.items():
        rows = []
        for name, (_, places, percent) in group.items():
            (r, re), (s, se) = real[name], sim[name]
            sure = abs(s - r) > 2.5 * sqrt(re ** 2 + se ** 2)
            if only_off and not sure:
                continue
            unit = "%" if percent else " "
            gap = f"{100 * (s - r) / abs(r):+.0f}%" if r else ""
            rows.append(f"  {name:<36}{r:>8.{places}f}{unit}{s:>8.{places}f}{unit}{2 * se:>6.{places}f} {gap:>6}{' *' if sure else ''}")
        if rows:
            lines += [title, *rows]
    return "\n".join(lines)
