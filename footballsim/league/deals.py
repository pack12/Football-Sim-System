"""What you can do about a player of yours. The commands and the browser both go through here."""
from __future__ import annotations

import copy
from typing import TYPE_CHECKING

from ..engine.players import Player
from .gms import AIFrontOffice, Answer, AssetValuer
from .money import RULES, Contract, cash
from .office import NotAllowed, Office
from .talks import ContractOffer, Negotiation, Response

if TYPE_CHECKING:
    from .league import League


def finish_trade(league: League, office: Office, other: str, sends: list[Player], gets: list[Player]) -> None:
    office.trade(league.mine, sends, other, gets)
    if not league.market:       # in the spring they still have time to fill up
        AIFrontOffice(office).settle(other)
    gone = {p.id for p in sends + gets}
    league.inbox = [o for o in league.inbox if not gone & {*o["gives"], *o["wants"]}]


def cap_change(league: League, office: Office, sends: list[Player], gets: list[Player]) -> str:
    stays = sum(league.contracts[p.id].trade(office.year, office.played, office.spring)[0].now for p in sends)
    return (f"Your cap space would go from {cash(office.space(league.mine))} to {cash(office.after_trade(league.mine, sends, gets))}"
            + (f"; {cash(stays)} already paid to who you send still counts." if stays > 0.05 else "."))


def judge_trade(league: League, office: Office, sends: list[Player], gets: list[Player]) -> tuple[str, Answer]:
    """(the other team, what its GM says). Raises when the trade is not possible at all."""
    if not office.trades_open:
        raise NotAllowed(f"The trade deadline was after week {RULES.trade_deadline}. Trades open again in the spring.")
    if not sends or not gets:
        raise KeyError("A trade needs a player on both sides.")
    if len({p.id for p in sends + gets}) < len(sends + gets):
        raise KeyError("Somebody is named twice.")
    owners = {t.name if (t := office.owner(p)) else None for p in gets}
    if len(owners) > 1:
        raise KeyError(f"They play for different teams: {', '.join(sorted(str(o) for o in owners))}.")
    other = owners.pop()
    if other in (None, league.mine):
        raise KeyError("You can only trade for players of another team.")
    if len(league.teams[league.mine].players) - len(sends) + len(gets) > RULES.roster:
        raise KeyError(f"You would have more than {RULES.roster} players. Release somebody first.")
    return other, AssetValuer(office).judge(other, league.mine, gets, sends)


def why_not_extend(league: League, office: Office, p: Player) -> str | None:
    last = league.contracts[p.id].last
    if last > office.year + 1:
        return f"{p.name} is signed through {last}. He talks once there are two years left or less."
    if Negotiation(office, p, league.mine).rounds_left <= 0:
        return f"{p.name}'s agent is not taking your calls this year."
    return None


def extended(office: Office, p: Player, deal: ContractOffer) -> Contract:
    """His contract as it would be. Nothing is signed."""
    trial = copy.deepcopy(office.league.contracts[p.id])
    trial.extend(office.year, deal.years, deal.pay, deal.guaranteed)
    return trial


def extra_now(office: Office, p: Player, deal: ContractOffer) -> float:
    """A new bonus already counts this year."""
    return extended(office, p, deal).cap_hit(office.year) - office.league.contracts[p.id].cap_hit(office.year)


def propose_extension(league: League, office: Office, p: Player, deal: ContractOffer) -> Response:
    """Signs it if he accepts. An offer he turns down uses up one of the tries."""
    if wrong := deal.problem() or why_not_extend(league, office, p):
        raise KeyError(wrong)
    more, room = extra_now(office, p, deal), office.space(league.mine)
    if more > max(0.0, room) + 1e-6:
        raise KeyError(f"The new bonus would add {cash(more)} to this year's cap, and you have {cash(room)}. "
                       "Offer less guaranteed money, or make room.")
    answer = Negotiation(office, p, league.mine).submit(deal)
    if answer.accepted:
        office.extend(league.mine, p, deal.years, deal.pay, deal.guaranteed)
    return answer


def release(league: League, office: Office, p: Player) -> str | None:
    """Returns the team that signs him right away, if one does."""
    office.cut(league.mine, p)
    if not league.market:
        AIFrontOffice(office).pick_up()
    owner = office.owner(p)
    return owner.name if owner else None


def explain_restructure(league: League, office: Office, p: Player, amount: float | None = None) -> tuple[float, str]:
    """(how much salary would move, what that means)"""
    c = league.contracts[p.id]
    most = c.can_restructure(office.year, office.played)
    amount = min(most, amount or most)
    n = len(c.ahead(office.year)[:RULES.bonus_years])
    if amount < 0.05:
        raise NotAllowed(f"{p.name}'s deal has nothing to move: it needs a later year and a salary above the minimum.")
    return amount, (f"Turning {cash(amount)} of {p.name}'s salary into a bonus frees {cash(amount * (1 - 1 / n))} this year. In return, "
                    f"{cash(amount / n)} more counts in each of the next {n - 1}, also if he leaves.")
