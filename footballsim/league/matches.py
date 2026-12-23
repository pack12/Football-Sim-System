"""Playing a week (diagram 25). Every game is a full one, also those nobody watches."""
from __future__ import annotations

import os
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from ..game.box_score import player_stats
from ..game.book import game_book
from ..game.deeds import game_deeds
from ..game.simulator import Game, GameSimulator
from ..game.teams import Team
from .schedule import Fixture
from .season import GameResult


class FullMatch:
    """Uses GameSimulator."""

    def play(self, home: Team, away: Team, seed: int, playoff: bool, keep_frames: bool = False) -> Game:
        return GameSimulator(home, away, seed, keep_frames, must_win=playoff).play_game()


def _play(job: tuple[Fixture, Team, Team, int, Path | None, dict | None]) -> GameResult:
    fixture, home, away, seed, page, story = job
    game = FullMatch().play(home, away, seed, bool(fixture.round), page is not None)
    if page:
        from ..game_viewer import write_game
        write_game(game, page, story=story)
    totals = player_stats(game)
    for who, line in game_deeds(game).items():
        totals[who].update(line)
    # Somebody can have two spots in a game, such as a starter who also returns kicks.
    stats: dict[int, dict[str, float]] = {}
    for (team, spot), line in totals.items():
        mine = stats.setdefault(game.teams[team].roster[spot].id, {})
        for k, v in line.items():
            mine[k] = round(mine.get(k, 0) + v, 1)
    stats = {id: {k: v for k, v in line.items() if v} for id, line in stats.items()}
    return GameResult(fixture.week, fixture.home, fixture.away, *game.final.score, game.final.quarter == 5, seed,
                      fixture.round, {k: v for k, v in stats.items() if v}, game_book(game) if page else None)


def workers() -> int:
    """Leaves the computer usable."""
    return max(1, min(8, (os.cpu_count() or 2) - 2))


def make_job(teams: dict[str, Team], fixtures: list[Fixture], i: int, league_seed: int, year: int,
             page: Path | None = None, story: dict | None = None) -> tuple:
    """Everything one game depends on."""
    f = fixtures[i]
    seed = (league_seed * 1_000_003 + year * 10_007 + f.week * 101 + i) % 2_147_483_647
    return f, teams[f.home], teams[f.away], seed, page, story


def play_week(teams: dict[str, Team], fixtures: list[Fixture], league_seed: int, year: int,
              watch: str | None = None, page: Path | None = None,
              progress: Callable[[int, int], None] | None = None, story: dict | None = None,
              ready: GameResult | None = None) -> list[GameResult]:
    """`watch` is the team whose game is written to `page`. `progress` hears how many games are done.
    `story` is for its commentator. `ready` is that game, if it was played already."""
    mine = next((i for i, f in enumerate(fixtures) if watch in (f.home, f.away)), None)
    jobs = [make_job(teams, fixtures, i, league_seed, year, *((page, story) if i == mine else ())) for i in range(len(fixtures))]
    done = {mine: ready} if ready and mine is not None else {}
    # The one with a page takes longest, so it goes first.
    order = sorted((i for i in range(len(jobs)) if i not in done), key=lambda i: jobs[i][4] is None)
    with ProcessPoolExecutor(min(workers(), max(1, len(order)))) as pool:
        running = {pool.submit(_play, jobs[i]): i for i in order}
        for n, game in enumerate(as_completed(running), 1 + len(done)):
            done[running[game]] = game.result()
            if progress:
                progress(n, len(jobs))
    return [done[i] for i in range(len(jobs))]
