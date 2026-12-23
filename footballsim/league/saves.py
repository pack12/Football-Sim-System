"""Several leagues side by side. Each one is a file in the saves folder, and a small note says which one is being
played. Loading another only changes the note, so no league is ever moved or overwritten."""
from __future__ import annotations

import random
import re
import shutil
from pathlib import Path

from .league import League, new_league
from .schedule import WEEKS
from .season_page import secret
from .viewing import check_viewing

FOLDER = Path("saves")
NOTE = "current.txt"
FIRST = "league"
LONGEST = 40


def current_save(folder: Path = FOLDER) -> Path:
    """The file that is being played, also when nothing exists yet."""
    note = folder / NOTE
    if note.exists():
        path = folder / f"{note.read_text(encoding='utf-8').strip()}.json"
        if path.parent == folder and path.exists():
            return path
    return folder / f"{FIRST}.json"


class Saves:
    def __init__(self, folder: Path = FOLDER):
        self.folder = folder
        self._known: dict[Path, tuple[tuple[int, int], dict]] = {}

    # --- names ------------------------------------------------------------

    def path(self, name: str) -> Path:
        """Of a save that exists."""
        path = next((p for p in self.files() if p.stem == name), None)
        if path is None:
            raise KeyError(f"There is no save called {name!r}.")
        return path

    def free(self, name: str) -> Path:
        """For a new one. A name is also a file name, so not everything goes."""
        name = " ".join(str(name).split())
        if not name:
            raise KeyError("Give the save a name.")
        if len(name) > LONGEST:
            raise KeyError(f"That name is too long. {LONGEST} characters is the most.")
        if not re.fullmatch(r"[^\W_][\w \-']*", name):
            raise KeyError("Use letters, numbers, spaces, dashes and apostrophes, and start with a letter or a number.")
        if any(p.stem.lower() == name.lower() for p in self.files()):
            raise KeyError(f"You already have a save called {name}.")
        return self.folder / f"{name}.json"

    def files(self) -> list[Path]:
        return sorted(self.folder.glob("*.json"), key=lambda p: -p.stat().st_mtime) if self.folder.exists() else []

    # --- looking ----------------------------------------------------------

    def about(self, path: Path) -> dict:
        s = path.stat()
        stamp = s.st_mtime_ns, s.st_size
        if path not in self._known or self._known[path][0] != stamp:
            try:
                about = describe(League.load(path))
            except (ValueError, KeyError, TypeError, AttributeError):
                about = {"broken": "This file is damaged, or is not a league."}
            self._known[path] = stamp, about | {"name": path.stem, "saved": s.st_mtime}
        return self._known[path][1]

    def all(self, playing: Path) -> list[dict]:
        """The one being played first, then the last played."""
        return sorted((self.about(p) | {"current": p == playing} for p in self.files()), key=lambda a: (not a["current"], -a["saved"]))

    # --- changing ---------------------------------------------------------

    def choose(self, path: Path) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / NOTE).write_text(path.stem, encoding="utf-8")

    def create(self, name: str, seed: int | None = None, viewing: dict | None = None) -> Path:
        path, viewing = self.free(name), check_viewing({} if viewing is None else viewing)
        league = new_league(random.randrange(1_000_000) if seed is None else seed)
        league.viewing = viewing
        league.save(path)
        return path

    def copy(self, name: str, to: str | None = None) -> Path:
        old = self.path(name)
        if to is None:
            n = 1
            while any(p.stem.lower() == (to := f"{name[:LONGEST - 9].rstrip()} copy{f' {n}' if n > 1 else ''}").lower() for p in self.files()):
                n += 1
        new = self.free(to)
        shutil.copyfile(old, new)
        return new

    def rename(self, name: str, to: str) -> Path:
        old = self.path(name)
        new = old.with_name(f"{' '.join(to.split())}.json") if to.strip().lower() == name.lower() and to.strip() else self.free(to)
        was_current = current_save(self.folder) == old
        old.rename(new)
        if was_current:
            self.choose(new)
        return new

    def remove(self, name: str) -> Path:
        """Out of the list, and into a folder where it can still be found."""
        old = self.path(name)
        bin = self.folder / "deleted"
        bin.mkdir(exist_ok=True)
        new, n = bin / old.name, 1
        while new.exists():
            n += 1
            new = bin / f"{old.stem} {n}.json"
        old.rename(new)
        return new


def describe(league: League) -> dict:
    """Enough to know it again. Says nothing about a result you have not asked for."""
    season, hidden = league.season, secret(league) if league.mine else None
    if league.market:
        when = f"spring, free agency round {league.market.round}"
    elif season is None or not season.results and season.year == league.year and not league.history:
        when = "before the first game"
    elif season.over:
        when = "the season is over" if not hidden else "the playoffs"
    else:
        when = f"week {season.week}" if season.week <= WEEKS else "the playoffs"
    team = league.teams.get(league.mine)
    out = {"team": team.full_name if team else "", "color": team.colors[0] if team and team.colors else "#3b443e", "year": league.year, "when": when,
           "seed": league.seed, "record": "", "titles": sum(h["mine"] == h["champion"] for h in league.history if h["mine"]), "seasons": len(league.history)}
    if team and season and season.year == league.year:
        out["record"] = season.standings(league.places, hidden).records[team.name].text()
    return out
