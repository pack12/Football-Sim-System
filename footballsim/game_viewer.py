"""Turns a finished game into one HTML page you can watch. Reads records and logs only.

The page itself is game_viewer.html. This file packs the game into it.
"""
from __future__ import annotations

import json
import re
import zlib
from pathlib import Path

from .engine.geometry import FIELD_WIDTH
from .engine.weapons import CATALOG
from .game.box_score import (credits, nullified, outcome, situation, stat_rows, tally, what_happened)
from .game.commentary import pack_commentary
from .game.simulator import Game, PlayRecord
from .game.teams import DEFENSE, OFFENSE, Team
from .league.talent import group_of, overall

PAGE = Path(__file__).with_name("game_viewer.html")
# None of these gets lost on the grass, and any two can be told apart.
COLORS = ("#b3261e", "#1f4e9e", "#e8a317", "#5b2a86", "#16202e", "#f2f2ee", "#d9601a", "#4fa3d9")
BIG_GAIN = 20
# What the caption under the field mentions while a play runs.
SHOWN = {"handoff", "fake_handoff", "throw", "catch", "interception", "scramble", "sack", "fumble", "recovered",
         "drop", "broken_up", "batted", "throw_away", "broken_tackle", "missed_tackle", "tackled", "ran_out",
         "touchdown", "kick", "kick_caught", "kick_landed", "kick_blocked", "muff", "return", "field_goal",
         "missed", "downed", "pressure", "flattened"}


def far_apart(a: str, b: str) -> bool:
    channels = lambda c: [int(c[i:i + 2], 16) for i in (1, 3, 5)]
    return sum((x - y) ** 2 for x, y in zip(channels(a), channels(b))) ** 0.5 > 130


def team_colors(home: Team, away: Team) -> tuple[str, str]:
    """The home team wears its own color. The visitors change if theirs is too close."""
    if not (home.colors and away.colors):
        return pick_colors(home.name, away.name)
    choices = (*away.colors, *COLORS)
    return home.colors[0], next(c for c in choices if far_apart(home.colors[0], c))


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


def squad(team: Team) -> tuple[list[dict], dict[str, int]]:
    """Everyone on a team for the roster tab, starters first, and where each depth chart spot is in it."""
    spots = {**{id: team.roster[id] for id in (*OFFENSE, *DEFENSE, "K", "P")}, **team.roster}
    order, place = [], {}
    for spot, man in spots.items():
        if team.players and any(man is m for _, m in order):
            place[spot] = next(i for i, (_, m) in enumerate(order) if m is man)
            continue
        place[spot] = len(order)
        order.append((spot, man))
    starts = {*OFFENSE, *DEFENSE, "K", "P"}
    seen = {man.id for _, man in order}
    rest = sorted((m for m in team.players if m.id not in seen), key=overall, reverse=True)
    rows = [(spot if spot in starts else "", m) for spot, m in order] + [("", m) for m in rest]
    return [{"spot": spot, "name": m.name, "short": m.short_name, "group": group_of(m), "number": m.number,
             "age": m.age, "overall": round(overall(m)), "weapon": m.weapon} for spot, m in rows], place


def pack_play(game: Game, p: PlayRecord, places: list[dict[str, int]]) -> dict:
    names, who = tuple(t.name for t in game.teams), game.who(p)
    b, a, log = p.before, p.after, p.log
    out = {
        "offense": b.offense, "quarter": b.quarter, "clock": round(b.clock, 1),
        "after": round(a.clock, 1) if a.quarter == b.quarter else 0, "phase": b.phase,
        "line": p.line, "togo": round(b.ball_on + b.distance, 1) if b.phase == "play" else None,
        "situation": situation(b, names), "text": outcome(p, names, who), "score": a.score, "timeouts": a.timeouts,
        "highlight": is_highlight(p),
        "credits": [[team, places[team][spot], stat, int(n)] for team, spot, stat, n in credits(game, p)],
    }
    if log:
        ids = list(log.sides)
        out |= {
            "men": [places[game.player(p, id)[0]][p.names.get(id, id)] for id in ids],
            "teams": [b.offense if log.sides[id] == "offense" else b.defense for id in ids],
            "weapons": [[e.time, ids.index(e.data["player"])] for e in log.events if e.kind == "weapon"],
            # Tenths of a yard, all in one list per frame: x, y for each player, then the ball.
            "frames": [[round(v * 10) for id in ids for v in f.players[id]] + [round(v * 10) for v in f.ball]
                       for f in log.frames],
            "events": [[e.time, e.kind, {k: who(v) if v in log.sides else v for k, v in e.data.items()
                                         if isinstance(v, str)}] for e in log.events if e.kind in SHOWN],
        }
    return out


def pack_game(game: Game, home_color: str | None = None, away_color: str | None = None, story: dict | None = None) -> dict:
    names = tuple(t.name for t in game.teams)
    colors = team_colors(*game.teams)
    squads, places = zip(*(squad(t) for t in game.teams))
    return {
        "names": names, "fullNames": [t.full_name for t in game.teams], "squads": squads, "colors": [home_color or colors[0], away_color or colors[1]], "width": FIELD_WIDTH,
        # The highlights open with the kickoff, whatever comes of it, so that a game always begins at the beginning.
        "plays": [pack_play(game, p, places) | {"talk": talk} | ({"highlight": True} if i == 0 else {})
                  for i, (p, talk) in enumerate(zip(game.plays, pack_commentary(game, story)))],
        # The box score as it stood after each play, so the page never gives away the ending.
        "stats": [[row[1:] for row in stat_rows(*tally(Game(game.teams, game.plays[:i + 1], game.final)))]
                  for i in range(len(game.plays))],
        "weapons": {w.name: [w.what, w.beat] for w in CATALOG.weapons.values()},
        "rows": [row[0] for row in stat_rows(*tally(game))],
    }


def write_game(game: Game, out: Path, home_color: str | None = None, away_color: str | None = None,
               story: dict | None = None) -> None:
    """`story` is what the commentator knows about the season."""
    for color in (home_color, away_color):
        if color and not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            raise ValueError(f"{color!r} is not a color like #b3261e")
    payload = json.dumps(pack_game(game, home_color, away_color, story), separators=(",", ":")).replace("</", "<\\/")
    out.write_text(PAGE.read_text(encoding="utf-8").replace("__DATA__", payload), encoding="utf-8")
