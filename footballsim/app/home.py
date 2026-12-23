"""What the Home screen shows: where you are in the year, and what you can do next."""
from __future__ import annotations

from ..engine.players import Player
from ..league.deals import cap_change
from ..league.gm_commands import needs, open_offer, what_is_wrong
from ..league.history import game_story, kept
from ..league.league import League
from ..league.money import RULES, cash
from ..league.office import Office
from ..league.schedule import WEEKS
from ..league.season import ROUNDS
from ..league.season_page import secret
from ..league.talent import group_of, overall
from ..league.turns import week_name


def pack_home(league: League) -> dict:
    if league.mine is None:
        return {"phase": "no team"}
    office, season = Office(league), league.season
    out = {"inbox": [_offer(league, office, o) for o in league.inbox], "next": None, "wrong": None, "last": None, "recent": None}
    if league.market:
        left = office.space(league.mine)
        return out | {"phase": "market", "round": league.market.round, "rounds": RULES.market_rounds,
                      "text": f"{len(league.free_agents)} players are looking for a team. You have "
                              f"{len(league.teams[league.mine].players)} players and {cash(left)} of cap space.",
                      "needs": needs(league), "offers": len(league.market.bids)}
    hidden = secret(league)
    if hidden:
        out["last"] = {"week": hidden.week, "name": week_name(hidden.week), "away": hidden.away, "home": hidden.home}
    if season and season.year == league.year:
        mine = [r for r in season.results if league.mine in (r.home, r.away) and r is not hidden]
        if mine:
            r = max(mine, key=lambda r: r.week)
            out["recent"] = {"week": r.week, "name": week_name(r.week), "score": list(r.score_of(league.mine)),
                             "opponent": r.away if r.home == league.mine else r.home, "headline": game_story(league, r, kept(league, r))["headline"]}
    if season and season.over:
        # That there is nothing left to play is no secret, but who won is.
        return out | ({"phase": "unseen"} if hidden else {"phase": "over", "champion": season.champion, "ending": _ending(league)})
    # Who comes next in the playoffs would give away how a hidden game ended.
    if not (hidden and season.week > WEEKS):
        out["next"] = _next_game(league)
    wrong = what_is_wrong(league)
    out["wrong"] = wrong.split("\n")[0] if wrong else None
    return out | {"phase": "unseen" if hidden else "ready"}


def _next_game(league: League) -> dict:
    season = league.season
    if season is None:
        return {"week": 1, "name": "Week 1", "opponent": None, "start": True, "yours": True}
    f = next((f for f in season.fixtures(season.week) if league.mine in (f.home, f.away)), None)
    out = {"week": season.week, "name": week_name(season.week), "opponent": None, "playoffs": season.week > WEEKS, "yours": bool(f)}
    if f:
        out |= {"opponent": f.away if f.home == league.mine else f.home,
                "where": "vs" if f.home == league.mine or f.round == ROUNDS[-1] else "at"}
    return out


def _ending(league: League) -> list[dict]:
    men = [p for p in league.teams[league.mine].players if league.contracts[p.id].last == league.year]
    return [_man(p) for p in sorted(men, key=lambda p: -overall(p))]


def _man(p: Player) -> dict:
    return {"id": p.id, "name": p.name, "group": group_of(p), "age": p.age, "overall": round(overall(p)), "weapon": p.weapon}


def _offer(league: League, office: Office, o: dict) -> dict:
    who, y = office.everybody(), office.year
    def deal(id: int) -> dict:
        c = league.contracts[id].trade(y, office.played, office.spring)[1]
        return _man(who[id]) | {"owed": round(sum(c.cap_hit(x) for x, _ in c.ahead(y)), 1), "until": c.last}
    out = o | {"get": [deal(p) for p in o["gives"]], "send": [deal(p) for p in o["wants"]], "problem": None}
    try:
        out["cap"] = cap_change(league, office, *open_offer(league, office, o))
    except KeyError as problem:
        out["problem"] = str(problem.args[0])
    return out
