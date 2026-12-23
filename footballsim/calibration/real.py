"""Reads nflverse play-by-play (CC BY 4.0, github.com/nflverse/nflverse-data)."""
from __future__ import annotations

import csv
import gzip
from itertools import groupby
from pathlib import Path

from .records import Drive, GameRecord, Snap

DATA = Path(__file__).resolve().parents[2] / "data"
RESULTS = {"Touchdown": "touchdown", "Field goal": "field_goal", "Missed field goal": "missed", "Punt": "punt",
           "Turnover": "turnover", "Opp touchdown": "turnover", "Turnover on downs": "downs", "End of half": "half"}
FOULS = {"Offensive Holding": "holding", "False Start": "false_start", "Defensive Offside": "offside",
         "Neutral Zone Infraction": "offside", "Encroachment": "offside", "Illegal Contact": "illegal_contact",
         "Defensive Holding": "illegal_contact", "Defensive Pass Interference": "pass_interference",
         "Face Mask": "face_mask", "Roughing the Passer": "roughing_passer"}


def number(row: dict, name: str) -> float:
    return float(row[name] or 0)


def read_season(year: int, folder: Path = DATA) -> list[GameRecord]:
    """The regular season."""
    path = folder / f"play_by_play_{year}.csv.gz"
    if not path.exists():
        raise FileNotFoundError(f"{path} is missing. README.md says where to get it.")
    with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["season_type"] == "REG"]
    return [read_game(list(plays)) for _, plays in groupby(rows, key=lambda r: r["game_id"])]


def read_game(rows: list[dict]) -> GameRecord:
    home = rows[0]["home_team"]
    game = GameRecord((int(rows[0]["home_score"]), int(rows[0]["away_score"])), [], [])
    kicked = False
    for _, part in groupby((r for r in rows if r["posteam"]), key=lambda r: (r["fixed_drive"], r["posteam"])):
        plays, first = list(part), None
        deepest = 0.0
        for r in plays:
            if r["play_type"] == "kickoff":
                kicked = True
                read_kickoff(r, game)
            if r["penalty"] == "1" and r["penalty_type"] and number(r, "penalty_yards"):
                game.fouls.append(FOULS.get(r["penalty_type"], "other"))
            if not r["down"] or r["two_point_attempt"] == "1":
                continue
            snap = read_snap(r, 0 if r["posteam"] == home else 1)
            deepest = max(deepest, 100 - number(r, "yardline_100"))
            first = first if first is not None else 100 - number(r, "yardline_100")
            if snap:
                game.snaps.append(snap)
                if snap.kind == "punt" and r["punt_blocked"] != "1":
                    back = 20.0 if r["punt_in_endzone"] == "1" and r["touchback"] == "1" else 0.0
                    game.punt_nets.append(number(r, "kick_distance") - number(r, "return_yards") - back)
        if first is not None:
            game.drives.append(Drive(0 if plays[0]["posteam"] == home else 1, first,
                                     RESULTS.get(plays[0]["fixed_drive_result"], "other"), deepest >= 80, kicked))
            kicked = False
    return game


def read_kickoff(r: dict, game: GameRecord) -> None:
    game.kickoffs += 1
    if r["touchback"] == "1":
        game.touchbacks += 1
    elif r["kickoff_returner_player_id"]:
        game.kick_returns.append(number(r, "return_yards"))


def read_snap(r: dict, team: int) -> Snap | None:
    kind = {"pass": "sack" if r["sack"] == "1" else "pass", "run": "scramble" if r["qb_scramble"] == "1" else "run",
            "punt": "punt", "field_goal": "field_goal", "qb_kneel": "kneel", "qb_spike": "spike"}.get(r["play_type"])
    if kind is None:
        return None
    return Snap(
        team, kind, int(r["down"]), number(r, "ydstogo"), 100 - number(r, "yardline_100"), int(r["qtr"]),
        number(r, "half_seconds_remaining"), int(number(r, "score_differential")), number(r, "yards_gained"),
        r["complete_pass"] == "1", r["interception"] == "1", r["fumble_lost"] == "1",
        float(r["air_yards"]) if r["air_yards"] else None, r["first_down_rush"] == "1" or r["first_down_pass"] == "1",
        r["touchdown"] == "1" and r["td_team"] == r["posteam"], r["field_goal_result"] == "made")
