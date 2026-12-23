"""What the league page shows about money, free agents and moves."""
from __future__ import annotations

from ..game.teams import Team
from .gm_commands import describe_inbox, what_is_wrong
from .gms import AssetValuer
from .league import League
from .money import RULES
from .office import CapAdvisor, Office
from .season_page import secret
from .talent import group_of, overall
from .talks import Agent


def pack_team(league: League, team: Team) -> dict:
    office = Office(league)
    out = {"space": round(office.space(team.name), 1), "next": round(office.space(team.name, league.year + 1), 1),
           "dead": round(league.caps[team.name].dead.get(league.year, 0.0), 1)}
    if team.name != league.mine:
        out["gm"] = league.gms[team.name].name
    return out


def pack_office(league: League) -> dict:
    office, me = Office(league), league.mine
    free = []
    for p in sorted(league.free_agents, key=lambda p: -overall(p)):
        years = 1 if overall(p) < 68 else 3 if p.age < 31 else 2
        agent = Agent(office, p) if me else None
        free.append([group_of(p), p.name, p.age, round(overall(p)), agent.asks(me, years) if me else 0, years,
                     agent.wishes.text() if me else "", league.old_teams.get(p.id, ""), p.id])
    s, m = league.season, league.market
    if m:
        phase = f"Spring {league.year}. Free agency, round {m.round} of {RULES.market_rounds}."
    elif s and s.over:
        phase = "The season is over. Last chance to keep players whose deals end." if not secret(league) else "Watch your last game first."
    else:
        phase = f"{league.year} season. " + (f"Trades are open until week {RULES.trade_deadline} is over." if office.trades_open
                                             else "The trade deadline has passed.")
    who = office.everybody()
    return {"cap": RULES.cap, "phase": phase, "free": free, "asks": bool(me),
            "moves": [[y, w, text, me in teams] for y, w, text, teams in reversed(league.news[-400:])],
            "inbox": describe_inbox(league) if me else [], "wrong": what_is_wrong(league) if me and not m else None,
            "bids": [[who[b.player].name, b.offer.text()] for b in m.bids] if m else [],
            "save": [text for _, text in CapAdvisor(office).ways_to_save(me, 8)] if me else []}


def plans(league: League) -> dict[str, str]:
    valuer = AssetValuer(Office(league))
    return {t: valuer.strategy(t).value for t in league.teams}
