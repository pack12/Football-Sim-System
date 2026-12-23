"""What you can do as general manager: `cap`, `free-agents`, `offer`, `cut`, `restructure`, `trade`, `shop`,
`accept` and `fill`. Everything that cannot be taken back is shown first, and done with --yes."""
from __future__ import annotations

from collections.abc import Callable

from ..engine.players import Player
from .deals import (cap_change, explain_restructure, finish_trade, judge_trade, propose_extension, release,
                    why_not_extend)
from .gms import AIFrontOffice
from .league import League
from .market import Bid
from .money import RULES, cash, make_contract
from .office import CapAdvisor, NotAllowed, Office, office_words
from .talent import GROUPS, STARTERS, group_of, overall, problems
from .talks import ContractOffer, Negotiation

ME = "python3 -m footballsim"
SMALLEST = 46       # men needed to play a game


def run(league: League, args) -> bool:
    """Returns whether anything changed."""
    todo: dict[str, Callable] = {"cap": show_cap, "free-agents": show_free_agents, "offer": offer, "cut": cut,
                                 "restructure": restructure, "trade": trade, "shop": shop, "accept": accept, "fill": fill}
    return bool(todo[args.command](league, Office(league), args))


def what_is_wrong(league: League) -> str | None:
    """Why your team cannot play this week."""
    office, men = Office(league), league.teams[league.mine].players
    wrong = problems(men)
    if len(men) < SMALLEST:
        wrong.append(f"{len(men)} players, and you need at least {SMALLEST}")
    if (room := office.space(league.mine)) < -0.05:
        wrong.append(f"{cash(-room)} over the cap (see `{ME} cap`)")
    if not wrong:
        return None
    return (f"Your team is not ready to play: {'; '.join(wrong)}.\n"
            f"`{ME} fill` signs inexpensive players for the empty places.")


def _own(league: League, office: Office, name: str) -> Player:
    try:
        return office.find(name, league.teams[league.mine].players)
    except KeyError:
        man = office.find(name)
        there = [p for p in league.teams[league.mine].players if name.lower() in p.name.lower()]
        if there:
            raise
        raise KeyError(f"{man.name} is not on your team.") from None


def _room(league: League, office: Office) -> str:
    y = office.year
    return f"Cap space: {cash(office.space(league.mine))} this year, {cash(office.space(league.mine, y + 1))} next year."


def show_cap(league: League, office: Office, args) -> None:
    team = league.find(args.team) if args.team else league.teams[league.mine]
    y, books = office.year, league.caps[team.name]
    print(f"{team.full_name}, {y} salary cap\n")
    print(f"  Limit            {cash(RULES.cap):>9}")
    if books.rollover:
        print(f"  Saved last year  {cash(books.rollover):>9}")
    print(f"  Players          {cash(office.payroll(team.name, y) - books.dead.get(y, 0)):>9}\n"
          f"  Players who left {cash(books.dead.get(y, 0)):>9}\n"
          f"  Space            {cash(office.space(team.name)):>9}\n"
          f"  Space in {y + 1}    {cash(office.space(team.name, y + 1)):>9}\n")
    print(f"  {'':<28}{'age':>4}{'rating':>8}{y:>9}{y + 1:>9}{'until':>7}")
    for p in sorted(team.players, key=lambda p: -league.contracts[p.id].cap_hit(y)):
        c = league.contracts[p.id]
        after = cash(c.cap_hit(y + 1)) if c.last > y else "-"
        print(f"  {group_of(p):<5}{p.name:<23}{p.age:>4}{overall(p):>8.0f}{cash(c.cap_hit(y)):>9}{after:>9}{c.last:>7}")
    if team.name == league.mine:
        advisor = CapAdvisor(office)
        print("\nThe biggest ways to make room:")
        for _, text in advisor.ways_to_save(team.name):
            print("  " + text)
        if warning := advisor.warn(team.name):
            print(warning)


def show_free_agents(league: League, office: Office, args) -> None:
    group = args.position.upper() if args.position else None
    if group and group not in GROUPS:
        raise KeyError(f"The positions are {', '.join(GROUPS)}.")
    men = sorted((p for p in league.free_agents if group in (None, group_of(p))), key=lambda p: -overall(p))
    print(f"  {'':<28}{'age':>4}{'rating':>8}{'asks':>9} a year")
    for p in men[:20 if group else 30]:
        talks = Negotiation(office, p, league.mine)
        years = 1 if overall(p) < 68 else 3 if p.age < 31 else 2
        note = talks.agent.wishes.text()
        print(f"  {group_of(p):<5}{p.name:<23}{p.age:>4}{overall(p):>8.0f}{cash(talks.agent.asks(league.mine, years)):>9} for {years}"
              f"   {note}" + (f"   (was with the {was})" if (was := league.old_teams.get(p.id)) else ""))
    print("\n" + _room(league, office))
    print(f'Make an offer with: {ME} offer "NAME" --years 2 --pay 3.5')


def offer(league: League, office: Office, args) -> bool:
    me = league.mine
    try:        # he means one of his own or somebody without a team
        p = office.find(args.player, league.teams[me].players + league.free_agents)
    except KeyError as problem:
        if "could be" in str(problem):
            raise
        p = office.find(args.player)
    free = any(q.id == p.id for q in league.free_agents)
    own = any(q.id == p.id for q in league.teams[me].players)
    if not free and not own:
        raise KeyError(f"{p.name} plays for the {office.owner(p).name}. You would have to trade for him.")
    talks = Negotiation(office, p, me)
    if office.just_cut(me, p):
        raise KeyError(f"You released {p.name} this year, so he will not come back before the spring.")
    if own and (wrong := why_not_extend(league, office, p)):
        raise KeyError(wrong)
    if args.pay is None:
        print(f"{office_words(p)}, {p.age}. He {talks.agent.wishes.text()}.")
        if own:
            print(f"He is signed through {league.contracts[p.id].last}. New years would come after that.")
        for years in range(1, RULES.longest_deal + 1):
            print(f"  For {years} year{'s' * (years > 1)} he asks {cash(talks.agent.asks(me, years))} a year.")
        print(f"He expects {talks.agent.usual_guarantee:.0%} of it guaranteed; more than that and he takes less a year.\n"
              f"{_room(league, office)}\n"
              f'Offer him a deal with: {ME} offer "{p.name}" --years 3 --pay {talks.agent.asks(me, 3)}')
        return False
    guaranteed = talks.agent.usual_guarantee if args.guaranteed is None else args.guaranteed / 100
    deal = ContractOffer(args.years, args.pay, guaranteed)
    if wrong := deal.problem():
        raise KeyError(wrong)
    y = office.year
    if free and league.market:          # everybody bids first, then he chooses
        league.market.bids = [b for b in league.market.bids if b.player != p.id]
        bid = Bid(me, p.id, deal.years, deal.pay, deal.guaranteed)
        promised = sum(b.first_hit(y) for b in league.market.bids)
        if promised + bid.first_hit(y) > office.space(me):
            raise KeyError(f"With your other offers, that is more than your {cash(office.space(me))} of cap space.")
        league.market.bids.append(bid)
        print(f"{p.name} has your offer: {deal.text()}. It would count {cash(bid.first_hit(y))} this year.\n"
              f"He decides when you play on, after every team has made its offers: {ME} next")
        return True
    if free:
        contract = make_contract(y, deal.years, deal.pay, deal.guaranteed, office.played)
        if len(league.teams[me].players) >= RULES.roster:
            raise KeyError(f"You already have {RULES.roster} players. Release or trade one first.")
        if contract.cap_hit(y) > office.space(me):
            raise KeyError(f"He would count {cash(contract.cap_hit(y))} this year, and you have {cash(office.space(me))}.")
        answer = talks.submit(deal)
        if answer.accepted:
            office.sign(me, p, contract)
    else:
        answer = propose_extension(league, office, p, deal)
    print(answer.text)
    if answer.accepted:
        c = league.contracts[p.id]
        print(f"He counts {cash(c.cap_hit(y))} this year and is signed through {c.last}. {_room(league, office)}")
    return True


def cut(league: League, office: Office, args) -> bool:
    p = _own(league, office, args.player)
    print(CapAdvisor(office).explain_cut(p))
    if not args.yes:
        print(f'He would become a free agent, open to anyone. To do it: {ME} cut "{p.name}" --yes')
        return False
    taken = release(league, office, p)
    print(f"{office_words(p)} is released. {_room(league, office)}")
    if taken:
        print(f"The {taken} sign him right away.")
    return True


def restructure(league: League, office: Office, args) -> bool:
    p = _own(league, office, args.player)
    amount, text = explain_restructure(league, office, p, args.amount)
    print(text)
    if not args.yes:
        print(f'To do it: {ME} restructure "{p.name}" --yes')
        return False
    office.restructure(league.mine, p, amount)
    print("Done. " + _room(league, office))
    return True


def _names(men: list[Player]) -> str:
    return " and ".join(office_words(p) for p in men)


def _describe_trade(league: League, office: Office, sends: list[Player], gets: list[Player]) -> None:
    y = office.year
    for title, men in (("You send", sends), ("You get", gets)):
        print(title + ":")
        for p in men:
            c = league.contracts[p.id].trade(y, office.played, office.spring)[1]
            left = sum(c.cap_hit(x) for x, _ in c.ahead(y))
            print(f"  {office_words(p)}, {p.age}, owed {cash(left)} through {c.last}" + (f", {p.weapon}" if p.weapon else ""))
    print(cap_change(league, office, sends, gets))


def trade(league: League, office: Office, args) -> bool:
    me = league.mine
    if not office.trades_open:
        raise NotAllowed(f"The trade deadline was after week {RULES.trade_deadline}. Trades open again in the spring.")
    sends = [_own(league, office, n) for n in args.send or []]
    gets = [office.find(n, [p for t in league.teams.values() if t.name != me for p in t.players]) for n in args.get or []]
    if not sends or not gets:
        raise KeyError(f'Name both sides: {ME} trade --send "NAME" --get "NAME" "NAME"')
    other, answer = judge_trade(league, office, sends, gets)
    _describe_trade(league, office, sends, gets)
    print(f"\nThe {other} ({league.gms[other].name}): {answer.why}")
    if not answer.yes:
        return False
    if not args.yes:
        print("Add --yes to the same command to make the trade.")
        return False
    finish_trade(league, office, other, sends, gets)
    print(f"It is done. {_room(league, office)}")
    return True


def shop(league: League, office: Office, args) -> None:
    if not office.trades_open:
        raise NotAllowed(f"The trade deadline was after week {RULES.trade_deadline}. Trades open again in the spring.")
    men = [_own(league, office, n) for n in args.player]
    found = AIFrontOffice(office).shop(men)
    if not found:
        print(f"Nobody gives a player you would want for {_names(men)}.")
        return
    print(f"For {_names(men)}, you could get:")
    for team, back in found:
        c = league.contracts[back[0].id]
        print(f"  {office_words(back[0])}, {back[0].age}, signed through {c.last}, from the {team}")
    ask = " ".join(f'"{p.name}"' for p in men)
    print(f'To make a deal: {ME} trade --send {ask} --get "{found[0][1][0].name}"')


def describe_inbox(league: League) -> list[str]:
    who = Office(league).everybody()
    return [f"{i}. The {o['team']} offer {_names([who[p] for p in o['gives']])} for {_names([who[p] for p in o['wants']])}."
            for i, o in enumerate(league.inbox, 1)]


def open_offer(league: League, office: Office, o: dict) -> tuple[list[Player], list[Player]]:
    """(who you would send, who you would get), if the offer still stands."""
    who = office.everybody()
    sends, gets = [who[p] for p in o["wants"]], [who[p] for p in o["gives"]]
    ids = {p.id for p in league.teams[league.mine].players}, {p.id for p in league.teams[o["team"]].players}
    if not {p.id for p in sends} <= ids[0] or not {p.id for p in gets} <= ids[1]:
        raise KeyError("That offer is off: somebody in it has moved.")
    if len(ids[0]) - len(sends) + len(gets) > RULES.roster:
        raise KeyError(f"You would have more than {RULES.roster} players. Release somebody first.")
    return sends, gets


def accept(league: League, office: Office, args) -> bool:
    if not league.inbox:
        raise KeyError("Nobody has offered you a trade this week.")
    if args.number is None or not 1 <= args.number <= len(league.inbox):
        print("\n".join(describe_inbox(league)) + f"\nLook closer with: {ME} accept 1")
        return False
    o = league.inbox[args.number - 1]
    sends, gets = open_offer(league, office, o)
    _describe_trade(league, office, sends, gets)
    if not args.yes:
        print(f"To take it: {ME} accept {args.number} --yes")
        return False
    finish_trade(league, office, o["team"], sends, gets)
    print(f"It is done. {_room(league, office)}")
    return True


def fill(league: League, office: Office, args) -> bool:
    before = len(league.teams[league.mine].players)
    ai = AIFrontOffice(office)
    if league.market:
        raise KeyError("Free agency is still going on. Fill up once it is over, when the rest is cheaper.")
    signed = ai.settle(league.mine)
    who = {p.name: p for p in league.teams[league.mine].players}
    print(f"Signed {len(signed)} for this year: {', '.join(office_words(who[n]) for n in signed)}." if signed else
          f"You already have {before} players.")
    print(_room(league, office))
    return bool(signed)


def needs(league: League) -> str:
    """The positions where you are short or weak, in a few words."""
    men = league.teams[league.mine].players
    out = []
    for g, n in STARTERS.items():
        best = sorted((overall(p) for p in men if group_of(p) == g), reverse=True)[:n]
        if len(best) < n:
            out.append(f"{g} ({n - len(best)} short)")
        elif min(best) < 68:
            out.append(f"{g} ({min(best):.0f})")
    return ", ".join(out)
