"""The league as one HTML page: every team, its roster and its coach. The page is page.html."""
from __future__ import annotations

import json
from pathlib import Path

from ..engine.weapons import CATALOG
from ..game.coach import Coach
from ..game.teams import DEFENSE, OFFENSE
from .league import League
from .earning import FEATS
from .gm_page import pack_office, pack_team, plans
from .season_page import pack_season
from .talent import GROUPS, group_of, overall

PAGE = Path(__file__).with_name("page.html")
WORDS = {"zone_coverage": "zone coverage", "man_coverage": "man coverage", "traffic": "contested catches",
         "arm_strength": "arm", "break_tackle": "breaking tackles", "elusiveness": "making men miss",
         "pass_block": "pass blocking", "run_block": "run blocking", "kick_accuracy": "accuracy",
         "finesse": "speed moves", "power": "power moves", "release": "releases"}


def skills(player) -> list[tuple[str, int]]:
    """What matters at his position, best first."""
    r = player.ratings
    names = GROUPS[group_of(player)][1]
    value = lambda k: round(getattr(r, k) if hasattr(r, k) else r.skill(k))
    return sorted(((WORDS.get(k, k).replace("_", " "), value(k)) for k in names), key=lambda s: -s[1])


def describe_coach(c: Coach) -> str:
    lean = c.philosophy.run_pass_balance
    parts = ["likes to run" if lean > 0.58 else "likes to throw" if lean < 0.42 else "balanced play caller",
             "blitzes a lot" if c.philosophy.blitz_rate > 0.62 else "rarely blitzes" if c.philosophy.blitz_rate < 0.38
             else "blitzes now and then"]
    if c.personality.aggression > 62:
        parts.append("bold on fourth down")
    elif c.personality.aggression < 38:
        parts.append("careful on fourth down")
    return ", ".join(parts)


def pack_league(league: League) -> dict:
    ranks = [sorted(league.teams.values(), key=lambda t: -f(league.strength(t)))
             for f in (sum, lambda s: s[0], lambda s: s[1])]
    teams, plan = [], plans(league)
    for t in league.teams.values():
        spots = {t.roster[id].id: id for id in (*OFFENSE, *DEFENSE, "K", "P") if id in t.roster}
        men = sorted(t.players, key=lambda p: (p.id not in spots, list(GROUPS).index(group_of(p)), -overall(p)))
        offense, defense = league.strength(t)
        teams.append({
            "name": t.name, "city": t.city, "colors": t.colors, "place": league.places[t.name],
            "coach": t.coach.name, "style": describe_coach(t.coach), "offense": round(offense), "defense": round(defense),
            "ranks": [r.index(t) + 1 for r in ranks], **pack_team(league, t), "plan": plan[t.name],
            "men": [{"id": p.id, "spot": spots.get(p.id, ""), "group": group_of(p), "name": p.name, "number": p.number,
                     "age": p.age, "overall": round(overall(p)), "weapon": p.weapon, "earned": league.earned.get(p.id), "skills": skills(p),
                     "hit": round(league.contracts[p.id].cap_hit(league.year), 1), "until": league.contracts[p.id].last} for p in men]})
    weapons = {w.name: {"rarity": w.rarity, "what": w.what, "beat": w.beat, "earn": FEATS[w.name].goal} for w in CATALOG.weapons.values()}
    return {"year": league.year, "mine": league.mine, "teams": teams, "weapons": weapons, "season": pack_season(league), "office": pack_office(league)}


def write_league(league: League, out: Path) -> None:
    payload = json.dumps(pack_league(league), separators=(",", ":")).replace("</", "<\\/")
    out.write_text(PAGE.read_text(encoding="utf-8").replace("__DATA__", payload), encoding="utf-8")
