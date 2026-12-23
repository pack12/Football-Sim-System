"""What a player did that a box score leaves out: tackles broken, blocks held, late touchdowns. Read from the
logs only, so it can be worked out for any game. League awards for Weapons are based on it."""
from __future__ import annotations

from collections import Counter, defaultdict

from ..engine.playbook import COVERAGES, ZONES
from .box_score import nullified, what_happened
from .simulator import Game, PlayRecord

DEEP = 20.0         # yards a throw travels past the line
LONG = 40.0         # yards for one catch
STUFF = 2.0         # a run that gains no more than this was stopped
LATE = 300.0        # seconds left in the fourth quarter
# Every statistic this file can produce, so a week without any can be recognized.
DEEDS = ("pass_tries", "sack_yards", "deep", "escapes", "late_td", "powered", "juked", "zone_yards", "contested", "long",
         "pass_blocks", "beaten", "run_blocks", "shed", "pressures", "stuffs", "batted", "forced")


def is_zone(call: str) -> bool:
    c = COVERAGES.get(call)
    return bool(c) and sum(job in ZONES for job in c.jobs.values()) >= 4


def play_deeds(game: Game, p: PlayRecord) -> list[tuple[int, str, str, float]]:
    """(team, depth chart spot, statistic, amount)"""
    out: list[tuple[int, str, str, float]] = []
    if not p.log or p.kind not in ("pass", "run") or nullified(p):
        return out
    log, b, a = p.log, p.before, p.after

    def give(play_id: str, stat: str, amount: float = 1) -> None:
        team, spot, _ = game.player(p, play_id)
        out.append((team, spot, stat, amount))

    def is_a(play_id: str, *positions: str) -> bool:
        return game.player(p, play_id)[2].position.value in positions

    what, yards = what_happened(p)
    on_offense = lambda id: log.sides.get(id) == "offense"
    if what in ("complete", "incomplete", "interception", "sack"):
        give("QB", "pass_tries")
    if what == "sack":
        give("QB", "sack_yards", -yards)
    if what == "complete":
        catch, throw = log.first("catch"), log.first("throw")
        man = catch.data["player"]
        if throw and throw.data["x"] - b.ball_on >= DEEP:
            give("QB", "deep")
        if is_zone(p.defense):
            give(man, "zone_yards", yards)
        if catch.data["contested"]:
            give(man, "contested")
        if yards >= LONG:
            give(man, "long")
        behind = b.score[b.defense] - b.score[b.offense]
        if a.score[b.offense] - b.score[b.offense] == 6 and 0 <= behind <= 8 and (b.quarter == 5 or b.quarter == 4 and b.clock <= LATE):
            give("QB", "late_td")
    # Only blocks a man made on his own count. A center has help on most plays, and a tackle has not.
    helped = {e.data["rusher"] for e in log.events if e.kind == "double_team"}
    for e in log.events:
        d = e.data
        if e.kind in ("missed_tackle", "broken_tackle") and on_offense(d["carrier"]):
            if is_a(d["carrier"], "QB"):
                give(d["carrier"], "escapes")
            else:
                give(d["carrier"], "juked" if d.get("evade") == "juke" else "powered")
        elif d.get("rusher") in helped and e.kind in ("contact", "rusher_free", "run_block", "shed_block"):
            continue
        elif e.kind == "contact":
            give(d["blocker"], "pass_blocks")
        elif e.kind == "rusher_free":
            give(d["blocker"], "beaten")
        elif e.kind == "run_block":
            give(d["blocker"], "run_blocks")
        elif e.kind == "shed_block":
            give(d["blocker"], "shed")
        elif e.kind == "fumble" and not on_offense(d["by"]):
            give(d["by"], "forced")
        elif e.kind == "tackled" and what == "run" and yards <= STUFF and not on_offense(d["player"]):
            give(d["player"], "stuffs")
        elif e.kind == "batted":
            give(d["player"], "batted")
    for c in log.pressure_credit:
        give(c.rusher_id, "pressures")
    return out


def game_deeds(game: Game) -> dict[tuple[int, str], Counter]:
    out: dict[tuple[int, str], Counter] = defaultdict(Counter)
    for p in game.plays:
        for team, spot, stat, amount in play_deeds(game, p):
            out[team, spot][stat] += amount
    return out
