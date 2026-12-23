"""Tables for the command line."""
from __future__ import annotations

from statistics import mean, median

from .drills import FRONT_SPOTS, LINE_SPOTS, RushResult
from .passplay import PassResult
from .runplay import RunResult

RUSH_HEADER = (f"{'look':<18}{'win%':>6}{'hold%':>7}{'pr2.5':>7}{'pr3.0':>7}{'sk2.7':>7}{'sk3.5':>7}"
               f"{'t.press':>9}{'flag%':>7}{'clean%':>8}   individual rush win % by 2.5 s")


def share(hits, total: int) -> float:
    return 100 * sum(hits) / max(1, total)


def rush_row(name: str, reps: list[RushResult]) -> str:
    n = len(reps)
    def by(time, limit):
        return time is not None and time <= limit
    pressures = [r.pressure_time for r in reps if r.pressure_time is not None]
    exchanges = [r.exchange_clean for r in reps if r.exchange_clean is not None]
    each = "  ".join(f"{id} {share((by(r.won_at.get(id), 2.5) for r in reps), n):.0f}"
                     for id in FRONT_SPOTS)
    clean = f"{share(exchanges, len(exchanges)):8.0f}" if exchanges else f"{'':>8}"
    wins = mean(share((by(r.won_at.get(id), 2.5) for r in reps), n) for id in FRONT_SPOTS)
    held = share((not any(by(t, 2.5) for t in r.beaten_at.values()) for r in reps), n)
    return (f"{name:<18}{wins:6.1f}{held:7.1f}"
            f"{share((by(r.pressure_time, 2.5) for r in reps), n):7.1f}"
            f"{share((by(r.pressure_time, 3.0) for r in reps), n):7.1f}"
            f"{share((r.outcome == 'sack' and r.end_time <= 2.7 for r in reps), n):7.1f}"
            f"{share((r.outcome == 'sack' and r.end_time <= 3.5 for r in reps), n):7.1f}"
            f"{median(pressures) if pressures else 0:9.2f}"
            f"{share((r.holding_calls > 0 for r in reps), n):7.1f}{clean}   {each}")


def blame_line(reps: list[RushResult]) -> str:
    total = sum(bool(r.fault) for r in reps)
    parts = [f"{id} {share((id in r.fault for r in reps), total):.0f}%" for id in (*LINE_SPOTS, "QB")]
    return "Who gave up the first pressure: " + "  ".join(parts)


PASS_HEADER = (f"{'':<15}{'cmp%':>6}{'yds/att':>8}{'yds/cmp':>8}{'aDOT':>6}{'YAC':>6}{'int%':>6}{'pbu%':>6}"
               f"{'drop%':>6}{'miss%':>6}{'sack%':>7}{'scr%':>6}{'away%':>6}{'press%':>7}{'time':>6}"
               f"{'sep':>6}{'20+%':>6}{'yd/play':>8}")


def pass_row(name: str, plays: list[PassResult]) -> str:
    n = len(plays)
    thrown = [p for p in plays if p.throw_time is not None]
    caught = [p for p in plays if p.outcome == "catch"]
    m = len(thrown)
    def avg(values):
        values = list(values)
        return mean(values) if values else 0.0
    return (f"{name:<15}{share((p.outcome == 'catch' for p in thrown), m):6.1f}"
            f"{avg(p.yards for p in thrown):8.1f}{avg(p.yards for p in caught):8.1f}"
            f"{avg(p.air_yards for p in thrown):6.1f}{avg(p.after_catch for p in caught):6.1f}"
            f"{share((p.outcome == 'interception' for p in thrown), m):6.1f}"
            f"{share((p.detail in ('broken_up', 'batted') for p in thrown), m):6.1f}"
            f"{share((p.detail == 'drop' for p in thrown), m):6.1f}"
            f"{share((p.detail in ('off_target', 'out_of_bounds') for p in thrown), m):6.1f}"
            f"{share((p.outcome == 'sack' for p in plays), n):7.1f}"
            f"{share((p.outcome == 'scramble' for p in plays), n):6.1f}"
            f"{share((p.outcome == 'throw_away' for p in plays), n):6.1f}"
            f"{share((p.pressured for p in plays), n):7.1f}{avg(p.throw_time for p in thrown):6.2f}"
            f"{avg(p.separation for p in thrown if p.separation is not None):6.2f}"
            f"{share((p.yards >= 20 for p in plays), n):6.1f}{avg(p.yards for p in plays):8.1f}")


def read_line(plays: list[PassResult]) -> str:
    thrown = [p for p in plays if p.read is not None]
    reads = "  ".join(f"{i + 1}: {share((p.read == i for p in thrown), len(thrown)):.0f}%" for i in range(5))
    who = "  ".join(f"{t} {share((p.target == t for p in thrown), len(thrown)):.0f}%"
                    for t in ("X", "H", "TE", "Z", "RB"))
    return f"Thrown to read {reads}   Targets {who}"


RUN_HEADER = (f"{'':<15}{'yds':>6}{'median':>8}{'before':>8}{'after':>7}{'<=0 %':>7}{'4+ %':>6}{'10+ %':>7}"
              f"{'20+ %':>7}{'miss':>6}{'fum%':>6}{'lost%':>6}{'flag%':>6}")


def run_row(name: str, runs: list[RunResult]) -> str:
    n = len(runs)
    if not n:
        return f"{name:<15} no runs"
    return (f"{name:<15}{mean(r.yards for r in runs):6.2f}{median(r.yards for r in runs):8.1f}"
            f"{mean(r.before_contact for r in runs):8.2f}"
            f"{mean(r.yards - r.before_contact for r in runs):7.2f}"
            f"{share((r.yards <= 0.5 for r in runs), n):7.1f}{share((r.yards >= 3.5 for r in runs), n):6.1f}"
            f"{share((r.yards >= 9.5 for r in runs), n):7.1f}{share((r.yards >= 19.5 for r in runs), n):7.1f}"
            f"{mean(r.missed_tackles for r in runs):6.2f}{share((r.fumble for r in runs), n):6.1f}"
            f"{share((r.lost for r in runs), n):6.1f}"
            f"{share((any(f.called for f in r.log.fouls) for r in runs), n):6.1f}")
