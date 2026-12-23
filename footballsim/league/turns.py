"""What moves a league forward. The commands and the browser both go through here, so they do the same."""
from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from ..game_viewer import write_game
from .briefing import brief
from .earning import award
from .gm_commands import what_is_wrong
from .gms import AIFrontOffice
from .history import archive
from .league import League
from .market import begin_offseason
from .matches import FullMatch, make_job, play_week
from .office import Office
from .schedule import WEEKS
from .season import ROUNDS, GameResult


def week_name(week: int) -> str:
    return f"Week {week}" if week <= WEEKS else ROUNDS[week - WEEKS - 1]


def take_over(league: League, name: str) -> None:
    """You run this team from now on. If you had another one, a computer GM gets it."""
    left = league.mine
    league.pick(name)
    league.inbox = []
    if league.market:
        league.market.bids = []
    elif left and left != league.mine:      # its new GM has to be able to play
        AIFrontOffice(Office(league)).settle(left)
    if league.season:
        league.season.unseen = None


@dataclass
class Week:
    number: int
    results: list[GameResult]
    ours: GameResult | None
    news: list[str]         # what the other teams did afterwards


def own_job(league: League) -> tuple | None:
    """Your next game, not played yet. None if you have none this week."""
    season = league.season
    fixtures = season.fixtures(season.week)
    i = next((i for i, f in enumerate(fixtures) if league.mine in (f.home, f.away)), None)
    if i is None:
        return None
    f = fixtures[i]
    story = brief(league, season.week, league.teams[f.home], league.teams[f.away], f.round)
    return make_job(league.teams, fixtures, i, league.seed, league.year, None, story)


def play_a_week(league: League, page: Path, progress: Callable[[int, int], None] | None = None,
                play: Callable = play_week, ready: GameResult | None = None) -> Week:
    """All of its games, then the computer teams' moves. Your own game goes to `page`, unless it is `ready`."""
    if league.season is None:
        league.start_season()
    season = league.season
    if season.over:
        raise KeyError("The season is over.")
    if wrong := what_is_wrong(league):
        raise KeyError(wrong)
    week = season.week
    more = {"progress": progress} if progress else {}
    fixtures = season.fixtures(week)
    if ours := next((f for f in fixtures if league.mine in (f.home, f.away)), None):
        more["story"] = brief(league, week, league.teams[ours.home], league.teams[ours.away], ours.round)
    if ready:
        more["ready"] = ready
    results = play(league.teams, fixtures, league.seed, league.year, league.mine, page, **more)
    for r in results:
        if r.book:
            league.books[week] = r.book
    results = [replace(r, book=None) for r in results]
    season.add(results, league.places)
    before = len(league.news)
    award(league)
    AIFrontOffice(Office(league)).pick_up()
    if week < WEEKS:
        AIFrontOffice(Office(league)).trade_week(random.Random(f"trades-{league.seed}-{league.year}-{week}"))
    ours = next((r for r in results if league.mine in (r.home, r.away)), None)
    return Week(week, results, ours, [m[2] for m in league.news[before:]])


def open_spring(league: League) -> None:
    if league.season is None or not league.season.over or league.market:
        raise KeyError("This season is not over yet.")
    league.season.unseen = None
    award(league)           # for a season that ended before there was such a thing
    archive(league)         # while everybody is still on his team, and past games can still be looked up
    begin_offseason(league)


def past_game(league: League, week: int, page: Path) -> GameResult:
    """The seed and the same teams give the same game."""
    me = league.mine
    r = next((r for r in league.season.results if r.week == week and me in (r.home, r.away)), None) if league.season else None
    if r is None:
        raise KeyError(f"Your team has not played in week {week}.")
    home, away = (Office(league).team_in_week(t, r.week) for t in (r.home, r.away))
    game = FullMatch().play(home, away, r.seed, bool(r.round), keep_frames=True)
    if game.final.score != (r.home_score, r.away_score):
        raise KeyError("That game was played by an older version of the simulator and cannot be shown again.")
    write_game(game, page, story=brief(league, week, home, away, r.round))
    return r
