"""What the league page shows about the season. While the result of your last game is a secret, there are
two versions of everything: what you know, and what happened."""
from __future__ import annotations

from collections import Counter

from .earning import FEATS, chasing, race
from .league import League
from .schedule import WEEKS
from .season import ROUNDS, SEEDS, GameResult
from .talent import group_of

LEADERS = (("Passing yards", "pass_yards"), ("Passing touchdowns", "pass_td"), ("Rushing yards", "rush_yards"),
           ("Rushing touchdowns", "rush_td"), ("Receiving yards", "catch_yards"), ("Catches", "catches"),
           ("Receiving touchdowns", "catch_td"), ("Sacks", "sacks"), ("Interceptions", "interceptions"),
           ("Tackles", "tackles"))


def secret(league: League) -> GameResult | None:
    """Your last game, until you have watched it or moved on."""
    s = league.season
    if s is None or s.unseen is None:
        return None
    return next((r for r in s.results if r.week == s.unseen and league.mine in (r.home, r.away)), None)


def stat_line(group: str, c: Counter) -> str:
    """A season in a few words."""
    n = lambda k: f"{c[k]:.0f}"
    parts = []
    if c["attempts"]:
        parts.append(f"{n('completions')} of {n('attempts')} for {n('pass_yards')} yards, {n('pass_td')} TD, {n('thrown_away')} int")
    if c["carries"] and (group in ("RB", "QB") or c["carries"] > 4):
        parts.append(f"{n('carries')} {'run' if round(c['carries']) == 1 else 'runs'} for {n('rush_yards')} yards, {n('rush_td')} TD")
    if c["catches"] and group != "QB":
        parts.append(f"{n('catches')} {'catch' if round(c['catches']) == 1 else 'catches'} for {n('catch_yards')} yards, {n('catch_td')} TD")
    one = lambda k, word: word if round(c[k]) == 1 else word + "s"
    if group in ("EDGE", "DT", "LB", "CB", "S") and c["tackles"]:
        parts.append(f"{n('tackles')} {one('tackles', 'tackle')}" + "".join(
            f", {n(k)} {word}" for k, word in (("sacks", one("sacks", "sack")), ("interceptions", "int"), ("broken_up", "broken up")) if c[k]))
    if c["fg_tried"]:
        parts.append(f"{n('fg_made')} of {n('fg_tried')} field goals")
    return "; ".join(parts)


def view(league: League, without: GameResult | None) -> dict:
    """Standings, leaders and player lines, leaving one game out."""
    season = league.season
    table = season.standings(league.places, without)
    who = {p.id: (p, t.name) for t in league.teams.values() for p in t.players}
    who |= {p.id: (p, "") for p in league.free_agents}
    totals = season.totals(without)
    rows = {}
    for team, r in table.records.items():
        place = league.places[team]
        inside = {t for t, p in league.places.items() if p == place}
        conference = {t for t, p in league.places.items() if p[0] == place[0]}
        text = lambda games: f"{sum(x == 1 for _, x in games)}-{sum(x == 0 for _, x in games)}" + (
            f"-{ties}" if (ties := sum(x == 0.5 for _, x in games)) else "")
        rows[team] = [r.text(), f"{r.percent:.3f}" if r.games else "", r.scored, r.allowed,
                      text(r.against(inside)), text(r.against(conference)), r.streak]
    leaders = []
    for title, key in LEADERS:
        best = sorted(((c[key], id) for id, c in totals.items() if c[key]), key=lambda x: (-x[0], x[1]))[:10]
        leaders.append([title, [[who[id][0].name, who[id][1], round(v)] for v, id in best]])
    return {
        "records": rows, "divisions": [[*place, teams] for place, teams in table.divisions().items()],
        "seeds": {c: table.seeds(c)[:SEEDS + 3] for c in dict.fromkeys(c for c, _ in league.places.values())},
        "leaders": leaders, "race": _race(league, without),
        "lines": {id: stat_line(group_of(who[id][0]), c) for id, c in totals.items() if id in who}}


def _race(league: League, without: GameResult | None) -> dict:
    """Who is after which Weapon: the leaders, and your own men who are closest."""
    line = lambda name, s: [s.player.name, s.team, FEATS[name].text(s.value), "" if FEATS[name].rate else FEATS[name].text(s.pace)]
    out = {"all": {name: [line(name, s) for s in men[:3]] for name, men in race(league, without).items()}, "mine": []}
    if league.mine:
        for name, s, place in chasing(league, league.mine, without):
            f = FEATS[name]
            out["mine"].append([s.player.id, s.player.name, name, f.text(s.value), "" if f.rate else f.text(s.pace),
                                f.text(s.mark), f.what.lstrip("% "), place])
    return out


def pack_season(league: League) -> dict | None:
    season = league.season
    if season is None:
        return None
    hidden = secret(league)
    results = {(r.week, r.home): r for r in season.results}
    games = []
    for f in season.schedule:
        r = results.get((f.week, f.home))
        games.append([f.week, f.home, f.away, f.round] + ([r.home_score, r.away_score, r.overtime, r is hidden] if r else []))
    # A championship you have not watched stays a secret too, and so does who is in the next round.
    return {"year": season.year, "week": season.week, "weeks": WEEKS, "lastWeek": season.last_week, "rounds": ROUNDS,
            "games": games, "known": view(league, hidden), "full": view(league, None) if hidden else None,
            "champion": season.champion, "past": league.champions}
