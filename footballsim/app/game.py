"""The league as the browser plays it. One lock, one league, and one long job at a time."""
from __future__ import annotations

import copy
import random
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path

from ..league.deals import cap_change, explain_restructure, finish_trade, judge_trade, propose_extension, release
from ..league.gm_commands import open_offer, what_is_wrong
from ..league.gms import AIFrontOffice
from ..league.history import kept, own_game, report, review
from ..league.league import League, new_league
from ..league.market import play_round
from ..league.office import Office, office_words
from ..league.talent import group_of, overall
from ..league.talks import ContractOffer
from ..league.page import pack_league
from ..league.saves import Saves
from ..league.season_page import secret
from ..league.turns import open_spring, own_job, past_game, play_a_week, take_over, week_name
from ..league.viewing import check_viewing
from .ahead import Ahead
from .home import pack_home
from .player import _own, pack_player, preview


class Busy(Exception):
    """A week is being played."""


class Game:
    def __init__(self, file: Path, ahead: bool = False):
        """`ahead`: play your next game quietly while you do something else."""
        self.file = file
        self.saves = Saves(file.parent)
        self.eager = ahead
        self._looked: League | None = None      # the league the next game was last prepared for
        self.lock = threading.RLock()
        self.job: dict | None = None            # {"text", "done", "total"}, while something long runs
        self.report: dict | None = None         # what came of the last long job
        self._thread: threading.Thread | None = None
        self._folder = tempfile.TemporaryDirectory(prefix="footballsim-")
        self._making = threading.Lock()
        self.ahead = Ahead(Path(self._folder.name))
        if file.exists():
            self.league = _with_schedule(League.load(file))
            self._stamp = self._look()
        else:
            self.league = new_league(random.randrange(1_000_000))
            self._save(self.league)

    # --- the file ---------------------------------------------------------

    def _look(self) -> tuple[int, int] | None:
        if not self.file.exists():
            return None
        s = self.file.stat()
        return s.st_mtime_ns, s.st_size

    def _save(self, league: League) -> None:
        league.save(self.file)
        self._stamp = self._look()

    def _fresh(self) -> League:
        """Typed commands change the same file, so look whether they did."""
        now = self._look()
        if now and now != self._stamp and not self.job:
            self.league, self._stamp = _with_schedule(League.load(self.file)), now
            if self.report and "error" not in self.report:      # old news, but he still has to hear what went wrong
                self.report = None
        return self.league

    # --- several leagues --------------------------------------------------

    def list_saves(self) -> dict:
        with self.lock:
            return {"saves": self.saves.all(self.file)}

    def _open(self, file: Path) -> None:
        """Reads it first, so that a broken file leaves everything as it is."""
        league = _with_schedule(League.load(file))
        self.file, self.league, self._looked, self.report = file, league, None, None
        self._stamp = self._look()
        self.saves.choose(file)

    def _with_saves(self, action: Callable[[], str]) -> dict:
        with self.lock:
            if self.job:
                raise Busy
            self._fresh()
            said = action()
            return self.state() | self.list_saves() | {"said": said}

    def load_save(self, name: str) -> dict:
        def action() -> str:
            try:
                self._open(self.saves.path(name))
            except (ValueError, TypeError, AttributeError):
                raise KeyError(f"{name} is damaged, or is not a league.") from None
            return f"{name} is loaded."
        return self._with_saves(action)

    def new_save(self, name: str, seed: int | None = None, viewing: dict | None = None) -> dict:
        def action() -> str:
            self._open(self.saves.create(name, seed, viewing))
            return f"{self.file.stem} is ready. Choose your team."
        return self._with_saves(action)

    def copy_save(self, name: str) -> dict:
        return self._with_saves(lambda: f"The copy is called {self.saves.copy(name).stem}.")

    def rename_save(self, name: str, to: str) -> dict:
        def action() -> str:
            old = self.saves.path(name)
            new = self.saves.rename(name, to)
            if self.file == old:
                self.file = new
                self._stamp = self._look()
                self.saves.choose(new)
            return f"It is called {new.stem} now."
        return self._with_saves(action)

    def delete_save(self, name: str) -> dict:
        def action() -> str:
            if self.saves.path(name) == self.file:
                raise KeyError("You are playing that one. Load another one first.")
            return f"{name} is gone from the list. The file is in {self.saves.remove(name).parent}, in case you want it back."
        return self._with_saves(action)

    # --- reading ----------------------------------------------------------

    def state(self) -> dict:
        with self.lock:
            league = self._fresh()
            if self.eager and not self.job and self._looked is not league:
                self._looked = league
                threading.Thread(target=self._look_ahead, args=(league,), daemon=True).start()
            return {"league": pack_league(league), "home": pack_home(league), "job": self.job, "report": self.report,
                    "viewing": league.viewing}

    def _look_ahead(self, league: League) -> None:
        if league.mine is None or league.market or league.season and league.season.over or what_is_wrong(league):
            return
        if league.season is None:
            league = copy.deepcopy(league)
            league.start_season()
        if job := own_job(league):
            self.ahead.prepare(job)

    def close(self) -> None:
        self.ahead.close()

    def watch(self, week: int) -> Path:
        """The page for one of your games. Made again from its seed if this program did not play it."""
        with self.lock:
            league = self._fresh()
            page = self._page(league, week)     # there as soon as your game is, also before the others are done
            if page.exists():
                return page
            league = copy.deepcopy(league)
        with self._making:
            if not page.exists():
                draft = page.with_suffix(".tmp")
                past_game(league, week, draft)
                draft.replace(page)
        return page

    def _page(self, league: League, week: int) -> Path:
        year = league.season.year if league.season else league.year
        return Path(self._folder.name) / f"{league.seed}-{league.mine}-{year}-{week}.html"

    def player(self, id: int) -> dict:
        with self.lock:
            return pack_player(self._fresh(), id)

    def result(self, week: int, year: int | None = None) -> dict:
        """The report of one of your games, this season's or one on record."""
        with self.lock:
            league = self._fresh()
            if year is not None and (league.season is None or year != league.season.year or league.season.year != league.year):
                if old := next((g for h in league.history if h["year"] == year for g in h["games"] if g["week"] == week), None):
                    return old
            r = own_game(league, week)
            if r is None or kept(league, r) or r is secret(league):       # nothing to work out, or nothing to tell
                return report(league, week)
            league = copy.deepcopy(league)
        out = report(league, week)          # plays it again, which takes a few seconds
        with self.lock:
            if self.league.season and self.league.season.year == out["year"] and self.league.mine == league.mine and week in league.books:
                self.league.books[week] = league.books[week]
        return out

    def history(self, year: int | None = None) -> dict:
        with self.lock:
            league = self._fresh()
            if year is None:
                return {"seasons": [{"year": h["year"], "champion": h["champion"], "mine": h["mine"], "review": h["review"] and
                                     {k: h["review"][k] for k in ("record", "place", "ending", "best")}} for h in reversed(league.history)],
                        "current": league.season.year if league.season and league.season.year == league.year else None}
            h = next((h for h in league.history if h["year"] == year), None)
            if h is None:
                raise KeyError(f"There is no record of {year}.")
            return {k: v for k, v in h.items() if k not in ("players", "games")} | {
                "games": [{k: g[k] for k in ("week", "name", "home", "away", "score", "overtime")} | {"headline": g["story"]["headline"]}
                          for g in h["games"]]}

    def review(self) -> dict:
        with self.lock:
            league = self._fresh()
            _need_team(league)
            if not (league.season and league.season.over) or league.season.unseen is not None:
                raise KeyError("The season is not over yet, or you have not seen how it ended.")
            if old := next((h["review"] for h in league.history if h["year"] == league.season.year), None):
                return old
            return review(league)

    def preview(self, id: int, deal: ContractOffer) -> dict:
        with self.lock:
            return preview(self._fresh(), id, deal)

    def shop(self, id: int) -> dict:
        """What the other teams would give for him."""
        with self.lock:
            league = copy.deepcopy(self._fresh())       # looking takes a moment, and nobody should wait for it
        p, office = _own(league, id), Office(league)
        if not office.trades_open:
            raise KeyError("The trade deadline has passed. Trades open again in the spring.")
        return {"offers": [{"team": team, "id": q.id, "name": q.name, "group": group_of(q), "age": q.age, "overall": round(overall(q)),
                            "until": league.contracts[q.id].last, "weapon": q.weapon, "cap": cap_change(league, office, [p], [q])}
                           for team, (q,) in AIFrontOffice(office).shop([p])]}

    # --- quick actions ----------------------------------------------------

    def _change(self, action: Callable[[League], str | dict]) -> dict:
        """On a copy, so that an action that fails halfway changes nothing."""
        with self.lock:
            if self.job:
                raise Busy
            league = copy.deepcopy(self._fresh())
            said = action(league)
            self._save(league)
            self.league = league
            return self.state() | (said if isinstance(said, dict) else {"said": said})

    def pick(self, team: str) -> dict:
        def action(league: League) -> str:
            if team not in league.teams:
                raise KeyError("There is no such team.")
            take_over(league, team)
            _with_schedule(league)
            self.report = None
            return f"You now run the {league.teams[team].full_name}."
        return self._change(action)

    def set_viewing(self, viewing: dict) -> dict:
        """How this save's games start from now on."""
        def action(league: League) -> str:
            league.viewing = check_viewing(viewing, league.viewing)
            return "Saved. Your games start this way from now on."
        return self._change(action)

    def seen(self) -> dict:
        def action(league: League) -> str:
            if league.season:
                league.season.unseen = None
            return ""
        return self._change(action)

    def fill(self) -> dict:
        def action(league: League) -> str:
            _need_team(league)
            if league.market:
                raise KeyError("Free agency is still going on. Fill up once it is over, when the rest is cheaper.")
            signed = AIFrontOffice(Office(league)).settle(league.mine)
            who = {p.name: p for p in league.teams[league.mine].players}
            return f"Signed {', '.join(office_words(who[n]) for n in signed)}." if signed else "Your roster is already full."
        return self._change(action)

    def accept(self, offer: dict) -> dict:
        def action(league: League) -> str:
            _need_team(league)
            o = next((o for o in league.inbox if o == offer), None)     # by content, in case the list has changed
            if o is None:
                raise KeyError("That offer is no longer on the table.")
            office = Office(league)
            sends, gets = open_offer(league, office, o)
            finish_trade(league, office, o["team"], sends, gets)
            return f"The trade is done. {' and '.join(p.name for p in gets)} joined you."
        return self._change(action)

    def extend(self, id: int, deal: ContractOffer) -> dict:
        def action(league: League) -> dict:
            answer = propose_extension(league, Office(league), _own(league, id), deal)
            return {"said": answer.text, "accepted": answer.accepted}
        return self._change(action)

    def cut(self, id: int) -> dict:
        def action(league: League) -> str:
            p = _own(league, id)
            taken = release(league, Office(league), p)
            return f"{p.name} is released." + (f" The {taken} sign him right away." if taken else "")
        return self._change(action)

    def restructure(self, id: int) -> dict:
        def action(league: League) -> str:
            office, p = Office(league), _own(league, id)
            amount, _ = explain_restructure(league, office, p)
            office.restructure(league.mine, p, amount)
            return f"{p.name}'s deal is restructured."
        return self._change(action)

    def trade(self, sends: list[int], gets: list[int]) -> dict:
        """The other GM has to agree now, whatever was said before."""
        def action(league: League) -> str:
            _need_team(league)
            office = Office(league)
            who = office.everybody()
            if any(id not in who for id in gets):
                raise KeyError("There is no such player.")
            men, back = [_own(league, id) for id in sends], [who[id] for id in gets]
            other, answer = judge_trade(league, office, men, back)
            if not answer.yes:
                raise KeyError(f"The {other} say no. {answer.why}")
            finish_trade(league, office, other, men, back)
            return f"The trade is done. {' and '.join(p.name for p in back)} joined you."
        return self._change(action)

    # --- long ones --------------------------------------------------------

    def _start(self, text: str, total: int, work: Callable[[League], dict]) -> dict:
        with self.lock:
            if self.job:
                raise Busy
            league = copy.deepcopy(self._fresh())
            stamp = self._stamp
            self.report = None
            self.job = {"text": text, "done": 0, "total": total}

        def run() -> None:
            try:
                report = work(league)
                with self.lock:
                    if self._look() != stamp:
                        raise KeyError("The league was changed from somewhere else in the meantime, so this was not saved. Try again.")
                    self._save(league)
                    self.league = league
            except KeyError as problem:
                report = {"error": str(problem.args[0])}
            except Exception as problem:        # shown on the page; the league is as it was before
                report = {"error": f"Something went wrong, and nothing was changed: {problem!r}"}
            with self.lock:
                self.report, self.job = report, None

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()
        return {"job": self.job}

    def _progress(self, done: int, total: int) -> None:
        with self.lock:
            if self.job:
                self.job = self.job | {"done": done, "total": total}

    def watch_now(self) -> dict:
        """Your game first. The job says when it is "ready" to be watched; the other games go on behind it."""
        return self.play(first=True)

    def play(self, first: bool = False) -> dict:
        with self.lock:
            league = self._fresh()
            _need_team(league)
            if league.market:
                raise KeyError("Free agency is not over yet.")
            if league.season and league.season.over:
                raise KeyError("The season is over.")
            if wrong := what_is_wrong(league):
                raise KeyError(wrong.split("\n")[0])
            week = league.season.week if league.season else 1
            games = len(league.season.fixtures(week)) if league.season else 16

        def work(league: League) -> dict:
            if league.season:
                league.season.unseen = None         # moving on, so there is nothing left to hide
            if league.season is None:
                league.start_season()
            draft, more = Path(self._folder.name) / "new.html", {}
            job = own_job(league) if first or self.eager else None
            if job and (first or self.ahead.ready(job)):
                more["ready"], page = self.ahead.take(job)
                page.replace(self._page(league, week))
                with self.lock:
                    self.job = self.job | {"done": 1, "ready": week}
            played = play_a_week(league, draft, self._progress, **more)
            if played.ours:
                if not more:
                    draft.replace(self._page(league, week))
                league.season.unseen = week
            return {"played": week, "yours": bool(played.ours), "news": [n for n in played.news if " earns " in n] + [n for n in played.news if " trade " in n]}

        return self._start(f"Playing {week_name(week).replace('Week', 'week')}", games, work)

    def spring(self) -> dict:
        """The next step of the offseason."""
        with self.lock:
            league = self._fresh()
            _need_team(league)
            if league.market:
                n = league.market.round
                text = f"Free agency, round {n}"
            elif league.season and league.season.over:
                n, text = 0, "Closing the year"
            else:
                raise KeyError("This season is not over yet.")

        def work(league: League) -> dict:
            if n == 0:
                open_spring(league)
                return {"news": []}
            before = len(league.news)
            yours = play_round(league)
            new = [m[2] for m in league.news[before:]]
            big = sorted((m for m in new if " sign " in m), key=lambda t: -float(t.rsplit("$", 1)[1].split("M")[0]))[:6]
            return {"round": n, "over": league.market is None, "yours": yours, "signed": sum(" sign " in m for m in new),
                    "news": big + [m for m in new if " trade " in m]}

        return self._start(text, 0, work)

    def wait(self) -> None:
        if self._thread:
            self._thread.join()


def _with_schedule(league: League) -> League:
    """As soon as you have a team you can see whom it plays. The schedule comes from the seed, so it is always the same."""
    if league.mine and league.season is None:
        league.start_season()
    return league


def _need_team(league: League) -> None:
    if league.mine is None:
        raise KeyError("Choose a team first.")


