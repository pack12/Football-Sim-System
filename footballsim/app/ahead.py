"""Plays your next game before you ask for it, so that it can open at once. A game depends only on its seed, the two
teams and what the commentator knows, so one that was made early is the very one you would have got. When any of those
change, it is made again."""
from __future__ import annotations

import hashlib
import signal
import threading
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from ..league.matches import _play
from ..league.season import GameResult


def mark_of(job: tuple) -> str:
    """The same for two jobs that give the same game."""
    fixture, home, away, seed, _, story = job
    teams = [(t.name, t.coach, t.colors, t.players) for t in (home, away)]
    return hashlib.sha256(repr((fixture, seed, teams, story)).encode()).hexdigest()


def _ignore_ctrl_c() -> None:
    signal.signal(signal.SIGINT, signal.SIG_IGN)        # the program itself says goodbye


class Ahead:
    def __init__(self, folder: Path, run: Callable[[tuple], GameResult] | None = None):
        self.folder = folder
        self.run = run or self._in_the_background
        self.changed = threading.Condition()
        self.have: tuple[str, GameResult, Path] | None = None
        self.wanted: tuple[str, tuple] | None = None
        self.working: str | None = None
        self.count = 0
        self._pool: ProcessPoolExecutor | None = None

    def _in_the_background(self, job: tuple) -> GameResult:
        """In another process, so the page stays quick."""
        if self._pool is None:
            self._pool = ProcessPoolExecutor(1, initializer=_ignore_ctrl_c)
        try:
            return self._pool.submit(_play, job).result()
        except Exception:
            self._pool = None       # a new one next time
            raise

    def prepare(self, job: tuple) -> None:
        """Returns at once. Only the newest wish counts."""
        with self.changed:
            self.wanted = mark_of(job), job
            if self.working or self.have and self.have[0] == self.wanted[0]:
                return
            self.working = self.wanted[0]
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self) -> None:
        while True:
            with self.changed:
                if self.wanted is None or self.have and self.have[0] == self.wanted[0]:
                    self.working = None
                    self.changed.notify_all()
                    return
                mark, job = self.wanted
                self.working = mark
                self.count += 1
                page = self.folder / f"ahead-{self.count}.html"
            try:
                result = self.run((*job[:4], page, job[5]))
            except Exception:           # it will be tried again when it is really needed, and complain then
                with self.changed:
                    self.working = self.wanted = None
                    self.changed.notify_all()
                return
            with self.changed:
                old, self.have = self.have, (mark, result, page)
                self.changed.notify_all()
            if old:
                old[2].unlink(missing_ok=True)

    def ready(self, job: tuple) -> bool:
        with self.changed:
            return bool(self.have) and self.have[0] == mark_of(job)

    def take(self, job: tuple) -> tuple[GameResult, Path]:
        """The game and its page. Waits if it is being made, and makes it if nobody did."""
        mark = mark_of(job)
        self.prepare(job)
        with self.changed:
            self.changed.wait_for(lambda: self.have and self.have[0] == mark or self.working is None)
            if self.have and self.have[0] == mark:
                _, result, page = self.have
                self.have = self.wanted = None
                return result, page
            self.count += 1
            page = self.folder / f"ahead-{self.count}.html"
        return self.run((*job[:4], page, job[5])), page

    def close(self) -> None:
        if self._pool:
            self._pool.shutdown(wait=False, cancel_futures=True)
