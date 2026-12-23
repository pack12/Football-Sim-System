"""What a commentator reads before a game: records, streaks, earlier meetings, who is in form, who is after a Weapon.
Only from what had happened before that week, so an old game is introduced the way it was at the time."""
from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

from ..game.deeds import DEEDS
from ..game.teams import Team
from .schedule import WEEKS
from .season import SEEDS, Season, Standings
from .talent import group_of

if TYPE_CHECKING:
    from .league import League

FORM = (("pass_yards", "passing yards", 280), ("rush_yards", "rushing yards", 100), ("catch_yards", "receiving yards", 100), ("sacks", "sacks", 2),
        ("interceptions", "interceptions", 2))
LEADS = (("rush_yards", "rushing yards", 200), ("catch_yards", "receiving yards", 250), ("pass_yards", "passing yards", 700), ("sacks", "sacks", 4),
         ("interceptions", "interceptions", 3), ("tackles", "tackles", 30))


def brief(league: League, week: int, home: Team, away: Team, round: str = "") -> dict:
    """Plain facts. How to say them is up to the commentator. Teams are 0 (home) and 1 (away)."""
    from .earning import FEATS, weeks_on_record
    season = league.season
    past = [r for r in season.results if r.week < week]
    pair = (home, away)
    table = Standings(league.places, past, season.year)
    out: dict = {"week": week, "round": round, "teams": [], "notes": [], "before": {}, "marks": {}, "bests": {},
                 "division": league.places[home.name] == league.places[away.name]}
    order = {c: table.seeds(c) for c in {league.places[t.name][0] for t in pair}}
    scored = sorted((r.scored / max(1, len(r.games)) for r in table.records.values()), reverse=True)
    allowed = sorted(r.allowed / max(1, len(r.games)) for r in table.records.values())
    for t in pair:
        r = table.records[t.name]
        games = max(1, len(r.games))
        out["teams"].append({
            "record": r.text(), "wins": r.wins, "losses": r.losses, "ties": r.ties, "games": len(r.games), "streak": r.streak,
            "place": table.division(league.places[t.name]).index(t.name) + 1, "where": " ".join(league.places[t.name]),
            "seed": order[league.places[t.name][0]].index(t.name) + 1, "in": order[league.places[t.name][0]].index(t.name) < SEEDS,
            "attack": scored.index(r.scored / games) + 1, "defense": allowed.index(r.allowed / games) + 1})
    out["met"] = _met(league, past, home.name, away.name)

    ids = {p.id: (team, p) for team, t in enumerate(pair) for p in t.players}
    before = Season(season.year, [], past)
    totals = before.totals()
    out["before"] = {id: {k: totals[id][k] for k in ("pass_yards", "rush_yards", "catch_yards", "sacks", "interceptions", "rush_td", "catch_td", "pass_td")
                          if totals[id][k]} for id in ids if id in totals}
    for key in ("rush_yards", "catch_yards", "pass_yards"):
        out["bests"][key] = max((line.get(key, 0) for r in past for line in r.stats.values()), default=0)
    note = lambda kind, id, weight, **words: out["notes"].append([weight, kind, ids[id][0], id, words])

    played = min(WEEKS, week - 1)
    if played >= 3:
        for key, what, least in LEADS:
            best = max(((c[key], -id) for id, c in totals.items()), default=(0, 0))
            if best[0] >= least and -best[1] in ids:
                note("leads", -best[1], 5, n=f"{best[0]:,.0f}", what=what)
    last = [r for r in past if r.week == max((x.week for x in past if {x.home, x.away} & {home.name, away.name}), default=0)]
    for t in pair:
        recent = max((r for r in past if t.name in (r.home, r.away)), key=lambda r: r.week, default=None)
        if recent is None or not last:
            continue
        for id, line in recent.stats.items():
            if id in ids and ids[id][1] in t.players:
                for key, what, least in FORM:
                    if line.get(key, 0) >= least:
                        note("form", id, 3 + line[key] / least / 4, n=f"{line[key]:.0f}", what=what)
    for id, (team, p) in ids.items():
        if _was_with(league, p, pair[1 - team].name, week):
            note("old_team", id, 6 if any(q.id == id for q in pair[team].roster.values()) else 1)

    # Who is after a Weapon, judged on the weeks these statistics exist for.
    kept = weeks_on_record(before)
    if kept >= 6:
        known = {r.week for r in past if not r.round and any(k in line for line in r.stats.values() for k in DEEDS)}
        sums = Season(season.year, [], [r for r in past if r.week in known]).totals()
        share = (kept + max(0, WEEKS - played)) / WEEKS
        for id, (team, p) in ids.items():
            if p.weapon or id not in sums:
                continue
            for f in FEATS.values():
                if group_of(p) not in f.positions or f.rate:
                    continue
                value, mark = f.value(sums[id]), f.mark * share
                if not round and value < mark:
                    out["marks"].setdefault(id, []).append([f.weapon, f.what, value, mark])
                if value * WEEKS / kept >= 0.95 * f.mark and value < mark and not round:
                    note("chase", id, 5.5, weapon=f.weapon, n=f"{value:.0f}", what=f.what)
    # One thing about each man, the best things first.
    best: dict[int, list] = {}
    for n in sorted(out["notes"], key=lambda n: (-n[0], n[3], n[1])):
        best.setdefault(n[3], n)
    out["notes"] = [n[1:] for n in best.values()][:14]
    return out


def _met(league: League, past: list, home: str, away: str) -> dict | None:
    """Their last meeting: this season, or in one on record."""
    for r in reversed(past):
        if {r.home, r.away} == {home, away}:
            return {"when": "season", "home": r.score_of(home)[0], "away": r.score_of(home)[1], "round": r.round}
    for h in reversed([h for h in league.history if h["year"] < league.season.year]):
        for week, a, b, x, y, _, round in reversed(h["results"]):
            if {a, b} == {home, away}:
                return {"when": "last year" if h["year"] == league.season.year - 1 else str(h["year"]), "home": x if a == home else y,
                        "away": y if a == home else x, "round": round}
    return None


def _was_with(league: League, p, other: str, week: int) -> bool:
    """Did he leave that team, as far as anybody wrote down?"""
    year = league.season.year
    if any(h["year"] < year and p.id in h["players"] and h["players"][p.id][4] == other for h in league.history[-2:]):
        return True
    return any((y, w) <= (year, week) and other in teams and f" {p.name} (" in text and (" trade " in text or " release " in text)
               for y, w, text, teams in league.news)
