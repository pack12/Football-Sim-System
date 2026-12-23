"""Plays games and turns them into the same records as real ones."""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor

from ..game.box_score import nullified, what_happened
from ..game.simulator import Game, GameSimulator
from ..game.teams import make_team
from .real import FOULS
from .records import Drive, GameRecord, Snap

KINDS = {"complete": "pass", "incomplete": "pass", "interception": "pass", "sack": "sack", "scramble": "scramble",
         "run": "run"}
SHARED = set(FOULS.values())


def play_record(seed: int) -> GameRecord:
    return read_game(GameSimulator(make_team("Home", seed), make_team("Away", seed), seed, keep_frames=False).play_game())


def play_games(count: int, first_seed: int = 1, workers: int = 9) -> list[GameRecord]:
    with ProcessPoolExecutor(workers) as pool:
        return list(pool.map(play_record, range(first_seed, first_seed + count)))


def read_game(game: Game) -> GameRecord:
    out = GameRecord(game.final.score, [], [])
    drive: Drive | None = None
    kicked = False
    for p in game.plays:
        b, a = p.before, p.after
        if p.foul and p.accepted:
            out.fouls.append(p.foul if p.foul in SHARED else "other")
        if p.kind in ("kickoff", "onside"):
            kicked = True
            out.kickoffs += 1
            if p.log.end_reason == "touchback":
                out.touchbacks += 1
            elif p.log.first("return"):
                start = p.log.first("return").data["x"]
                end = 100 - a.ball_on if a.offense != b.offense and a.phase == "play" else 0.0
                out.kick_returns.append(start - end)
        if b.phase != "play":
            drive = None
            continue
        if drive is None or drive.team != b.offense:
            drive = Drive(b.offense, b.ball_on, "half", False, kicked)
            kicked = False
            out.drives.append(drive)
        drive.red_zone |= b.ball_on >= 80
        scored = a.score[b.offense] - b.score[b.offense]
        snap = None
        if p.kind == "kneel":
            snap = "kneel"
        elif p.kind in ("punt", "field_goal") and p.log:
            snap = p.kind
        elif p.kind in ("pass", "run") and not nullified(p):
            snap = KINDS[what_happened(p)[0]]
        if snap:
            s = Snap(b.offense, snap, b.down, b.distance, b.ball_on, b.quarter, b.half_left, b.lead)
            if snap == "field_goal":
                s.good = scored == 3
            if snap == "punt" and a.offense != b.offense and a.phase == "play" and not p.log.first("kick_blocked"):
                out.punt_nets.append(100 - a.ball_on - b.ball_on)
            if snap in ("pass", "sack", "scramble", "run"):
                what, s.yards = what_happened(p)
                lost = len(p.log.possession_changes) % 2 == 1
                s.complete, s.intercepted = what == "complete", what == "interception"
                s.fumble_lost = lost and not s.intercepted
                s.touchdown = scored == 6
                s.first_down = not lost and (s.yards >= b.distance or s.touchdown)
                throw = p.log.first("throw")
                s.air = throw.data["x"] - b.ball_on if throw else None
            out.snaps.append(s)
        # How the drive ended, if this play ended it.
        if scored == 6:
            drive.result = "touchdown"
        elif scored == 3:
            drive.result = "field_goal"
        elif a.score[1 - b.offense] > b.score[1 - b.offense]:
            drive.result = "turnover" if p.log and p.log.possession_changes else "other"
        elif a.phase == "play" and a.offense != b.offense and a.quarter - b.quarter != 1 or \
                a.phase == "play" and a.offense != b.offense and b.quarter != 2:
            drive.result = "punt" if p.kind == "punt" else "missed" if p.kind == "field_goal" else \
                "turnover" if p.log and p.log.possession_changes else "downs"
    return out
