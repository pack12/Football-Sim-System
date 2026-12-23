"""Turns a finished game into one HTML page you can watch. Reads records and logs only.

The page itself is game_viewer.html. This file packs the game into it.
"""
from __future__ import annotations

import json
import re
import zlib
from pathlib import Path

from .engine.geometry import FIELD_WIDTH
from .game.box_score import (nullified, outcome, situation, stat_rows, tally, what_happened)
from .game.simulator import Game, PlayRecord

PAGE = Path(__file__).with_name("game_viewer.html")
# None of these gets lost on the grass, and any two can be told apart.
COLORS = ("#b3261e", "#1f4e9e", "#e8a317", "#5b2a86", "#16202e", "#f2f2ee", "#d9601a", "#4fa3d9")
BIG_GAIN = 20
# What the caption under the field mentions while a play runs.
SHOWN = {"handoff", "fake_handoff", "throw", "catch", "interception", "scramble", "sack", "fumble", "recovered",
         "drop", "broken_up", "batted", "throw_away", "broken_tackle", "missed_tackle", "tackled", "ran_out",
         "touchdown", "kick", "kick_caught", "kick_landed", "kick_blocked", "muff", "return", "field_goal",
         "missed", "downed", "pressure"}


def pick_colors(home: str, away: str) -> tuple[str, str]:
    """A name always gets the same color, unless its opponent already has it."""
    first = zlib.crc32(home.encode()) % len(COLORS)
    second = zlib.crc32(away.encode()) % len(COLORS)
    return COLORS[first], COLORS[second if second != first else (second + 1) % len(COLORS)]


def is_highlight(p: PlayRecord) -> bool:
    """Points, turnovers and long gains."""
    if p.before.score != p.after.score:
        return p.kind != "extra_point"
    if not p.log or nullified(p):
        return False
    if p.kind in ("pass", "run"):
        return bool(p.log.possession_changes) or what_happened(p)[1] >= BIG_GAIN
    return bool(p.log.first("kick_blocked") or p.log.first("muff") or p.log.first("fumble")
                or p.kind == "onside" or p.log.end_reason == "missed_field_goal")


def label(play_id: str, names: dict[str, str]) -> str:
    """Special teams regulars have no position worth showing."""
    name = names.get(play_id, play_id)
    return "" if re.fullmatch(r"[KR]\d+", name) else name


def pack_play(p: PlayRecord, names: tuple[str, str]) -> dict:
    b, a, log = p.before, p.after, p.log
    out = {
        "offense": b.offense, "quarter": b.quarter, "clock": round(b.clock, 1),
        "after": round(a.clock, 1) if a.quarter == b.quarter else 0, "phase": b.phase,
        "line": p.line, "togo": round(b.ball_on + b.distance, 1) if b.phase == "play" else None,
        "situation": situation(b, names), "text": outcome(p, names), "score": a.score, "timeouts": a.timeouts,
        "highlight": is_highlight(p),
    }
    if log:
        ids = list(log.sides)
        out |= {
            "labels": [label(id, p.names) for id in ids],
            "teams": [b.offense if log.sides[id] == "offense" else b.defense for id in ids],
            # Tenths of a yard, all in one list per frame: x, y for each player, then the ball.
            "frames": [[round(v * 10) for id in ids for v in f.players[id]] + [round(v * 10) for v in f.ball]
                       for f in log.frames],
            "events": [[e.time, e.kind, {k: label(v, p.names) if v in log.sides else v for k, v in e.data.items()
                                         if isinstance(v, str)}] for e in log.events if e.kind in SHOWN],
        }
    return out


def pack_game(game: Game, home_color: str | None = None, away_color: str | None = None) -> dict:
    names = tuple(t.name for t in game.teams)
    colors = pick_colors(*names)
    return {
        "names": names, "colors": [home_color or colors[0], away_color or colors[1]], "width": FIELD_WIDTH,
        "plays": [pack_play(p, names) for p in game.plays],
        # The box score as it stood after each play, so the page never gives away the ending.
        "stats": [[row[1:] for row in stat_rows(*tally(Game(game.teams, game.plays[:i + 1], game.final)))]
                  for i in range(len(game.plays))],
        "rows": [row[0] for row in stat_rows(*tally(game))],
    }


def write_game(game: Game, out: Path, home_color: str | None = None, away_color: str | None = None) -> None:
    for color in (home_color, away_color):
        if color and not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            raise ValueError(f"{color!r} is not a color like #b3261e")
    payload = json.dumps(pack_game(game, home_color, away_color), separators=(",", ":")).replace("</", "<\\/")
    out.write_text(PAGE.read_text(encoding="utf-8").replace("__DATA__", payload), encoding="utf-8")
