"""Everything about one player: all his skills, his contract, how close he is to a Weapon, and what you can do."""
from __future__ import annotations

from statistics import mean

from ..engine.players import Player
from ..league.deals import explain_restructure, extended, extra_now, why_not_extend
from ..league.earning import FEATS, race
from ..league.history import career, timeline
from ..league.league import League
from ..league.money import RULES, cash
from ..league.office import CapAdvisor, NotAllowed, Office
from ..league.page import WORDS
from ..league.season_page import secret
from ..league.talent import GROUPS, STARTERS, group_of, overall
from ..league.talks import ContractOffer, Negotiation

BODY = ("speed", "strength", "agility", "awareness", "stamina", "durability")
MORE_WORDS = {"press": "press coverage", "ball_security": "holding on to the ball", "leg": "kicking power",
              "durability": "durability (no injuries yet)"}


def _value(p: Player, skill: str) -> float:
    return getattr(p.ratings, skill) if skill in BODY else p.ratings.skill(skill)


def skills(league: League, p: Player) -> list[dict]:
    """All of them. `counts` marks the ones behind his overall rating; `usual` is the average starter there."""
    group = group_of(p)
    starters = []
    for t in league.teams.values():
        starters += sorted((q for q in t.players if group_of(q) == group), key=overall, reverse=True)[:STARTERS[group]]
    matter = GROUPS[group][1]
    names = [*sorted(matter, key=lambda k: -matter[k]), *(k for k in (*p.ratings.skills, *BODY) if k not in matter)]
    return [{"name": (MORE_WORDS | WORDS).get(k, k.replace("_", " ")), "value": round(_value(p, k)), "counts": k in matter,
             "usual": round(mean(_value(q, k) for q in starters))} for k in names]


def contract(league: League, p: Player) -> dict | None:
    c, y = league.contracts.get(p.id), league.year
    if c is None:
        return None
    return {"until": c.last, "years": [{"year": x, "salary": round(n.salary, 1), "bonus": round(n.bonus_share, 1),
                                        "safe": round(n.guaranteed, 1), "hit": round(c.cap_hit(x), 1)} for x, n in c.ahead(y)]}


def chase(league: League, p: Player) -> list[dict]:
    """How far he is with each Weapon he could earn."""
    if p.weapon:
        return []
    out, standings = [], race(league, secret(league) if league.mine else None)
    for name, f in FEATS.items():
        if group_of(p) in f.positions:
            place, s = next(((i, s) for i, s in enumerate(standings.get(name, []), 1) if s.player.id == p.id), (0, None))
            out.append({"weapon": name, "what": f.what.lstrip("% "), "mark": f.text(s.mark if s else f.mark), "place": place,
                        "value": f.text(s.value) if s else "", "pace": f.text(s.pace) if s and not f.rate else ""})
    return out


def pack_player(league: League, id: int) -> dict:
    office = Office(league)
    p = office.everybody().get(id)
    if p is None:
        raise KeyError("There is no such player.")
    team = office.owner(p)
    out = {"id": p.id, "name": p.name, "group": group_of(p), "age": p.age, "number": p.number, "overall": round(overall(p)),
           "team": team.name if team else "", "spot": next((k for k, q in team.roster.items() if q.id == p.id), "") if team else "",
           "weight": round(p.body.weight), "weapon": p.weapon, "earned": league.earned.get(p.id), "skills": skills(league, p),
           "contract": contract(league, p), "chase": chase(league, p), "mine": None, "career": career(league, p.id), "news": timeline(league, p.name)}
    if team and team.name == league.mine:
        out["mine"] = _actions(league, office, p)
    return out


def _actions(league: League, office: Office, p: Player) -> dict:
    talks = Negotiation(office, p, league.mine)
    e = office.cut_effect(p)
    try:
        amount, text = explain_restructure(league, office, p)
        move = {"amount": round(amount, 1), "text": text}
    except NotAllowed as no:
        move = {"amount": 0, "text": str(no.args[0])}
    return {"extend": why_not_extend(league, office, p) or "", "wants": talks.agent.wishes.text(), "tries": talks.rounds_left,
            "asks": [talks.agent.asks(league.mine, n) for n in range(1, RULES.longest_deal + 1)],
            "guaranteed": round(100 * talks.agent.usual_guarantee), "cut": CapAdvisor(office).explain_cut(p),
            "saved": round(e.saved, 1), "restructure": move, "trades": office.trades_open,
            "space": round(office.space(league.mine), 1)}


def preview(league: League, id: int, deal: ContractOffer) -> dict:
    """What an extension would do to the cap, before anybody is asked."""
    office = Office(league)
    p = _own(league, id)
    if wrong := deal.problem() or why_not_extend(league, office, p):
        return {"ok": False, "text": wrong}
    more, room, y = extra_now(office, p, deal), office.space(league.mine), office.year
    c = extended(office, p, deal)
    hits = ", ".join(f"{cash(c.cap_hit(x))} in {x}" for x, _ in c.ahead(y))
    if more > max(0.0, room) + 1e-6:
        return {"ok": False, "text": f"The new bonus would add {cash(more)} to this year's cap, and you have {cash(room)}. "
                                     "Offer less guaranteed money, or make room."}
    return {"ok": True, "text": f"Signed through {c.last}. He would count {hits}. {cash(deal.pay * deal.years)} of new money in all."}


def _own(league: League, id: int) -> Player:
    p = next((p for p in league.teams[league.mine].players if p.id == id), None) if league.mine else None
    if p is None:
        raise KeyError("He is not on your team.")
    return p
