"""The book of a game: what will still be known about it when it can no longer be replayed. Read from the logs."""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict

from .box_score import outcome, player_stats, stat_rows, tally
from .coach import WinModel
from .simulator import Game

# What a line of statistics is worth when a best player is chosen. Only used to rank people in one game or season.
WORTH = {"pass_yards": 0.04, "pass_td": 4, "thrown_away": -3, "sacked": -0.5, "rush_yards": 0.1, "rush_td": 6, "catch_yards": 0.1,
         "catch_td": 6, "catches": 0.3, "fg_made": 2.5, "tackles": 0.7, "sacks": 4, "interceptions": 6, "broken_up": 2, "forced": 3,
         "stuffs": 1, "pressures": 0.7}
OFFENSE_GROUPS = ("QB", "RB", "WR", "TE", "OL", "K")


def impact(line: Counter | dict) -> float:
    return sum(w * line.get(k, 0) for k, w in WORTH.items())


def clock(p) -> str:
    s = p.after if p.after.quarter == p.before.quarter else p.before
    left = max(0, int(p.after.clock)) if s is p.after else 0
    return f"{'OT' if p.before.quarter == 5 else f'Q{p.before.quarter}'} {left // 60}:{left % 60:02d}"


def told(p, names: tuple[str, str], game: Game) -> str:
    """The play in words, without who called time out or a penalty that did not count."""
    return re.sub(r" \[timeout [^\]]*\]| \([^()]*, declined\)", "", outcome(p, names, game.who(p)))


def game_book(game: Game) -> dict:
    from ..league.talent import group_of        # the league is built on top of the game, so not at the top
    from .deeds import game_deeds
    names = tuple(t.name for t in game.teams)
    wins = WinModel().win_chance
    quarters = [[0, 0] for _ in range(5 if game.final.quarter == 5 else 4)]
    scoring, swings, deficit, changes, leader = [], [], [0, 0], 0, None
    for p in game.plays:
        b, a = p.before, p.after
        for team in (0, 1):
            got = a.score[team] - b.score[team]
            quarters[b.quarter - 1][team] += got
            deficit[team] = max(deficit[team], a.score[1 - team] - a.score[team])
        if a.score != b.score:
            team = 0 if a.score[0] - b.score[0] >= a.score[1] - b.score[1] else 1
            if p.kind in ("extra_point", "two_point") and scoring:      # belongs to the touchdown
                scoring[-1][3:] = a.score
            else:
                scoring.append([clock(p), names[team], told(p, names, game), *a.score])
            ahead = None if a.score[0] == a.score[1] else 0 if a.score[0] > a.score[1] else 1
            if ahead is not None:
                changes += leader is not None and ahead != leader
                leader = ahead
        if p.log:
            swings.append((wins(a, 0) - wins(b, 0), p))
    out = {"names": names, "score": game.final.score, "quarters": quarters, "scoring": scoring, "deficit": deficit, "changes": changes,
           "stats": [list(row) for row in stat_rows(*tally(game))], "turning": None, "stars": []}
    won = (game.final.score[0] > game.final.score[1]) - (game.final.score[0] < game.final.score[1])
    if swings:
        # The play that did most for whoever won.
        swing, p = max(swings, key=lambda s: s[0] * won if won else abs(s[0]))
        team = 0 if swing > 0 else 1
        before, after = (wins(x, team) for x in (p.before, p.after))
        out["turning"] = {"when": clock(p), "text": told(p, names, game), "team": names[team],
                          "before": round(100 * before), "after": round(100 * after)}
    lines: dict[tuple[int, int], Counter] = defaultdict(Counter)
    who = {}
    for source in (player_stats(game), game_deeds(game)):
        for (team, spot), line in source.items():
            man = game.teams[team].roster[spot]
            who[man.id] = man
            lines[team, man.id].update(line)
    for team in (0, 1):
        for attack in (True, False):
            men = [(impact(c), id, c) for (t, id), c in lines.items() if t == team and (group_of(who[id]) in OFFENSE_GROUPS) == attack]
            if men:
                _, id, c = max(men, key=lambda x: (x[0], -x[1]))
                out["stars"].append([names[team], id, who[id].name, group_of(who[id]), {k: round(v, 1) for k, v in c.items() if v}])
    return json.loads(json.dumps(out))      # exactly what a saved one looks like
