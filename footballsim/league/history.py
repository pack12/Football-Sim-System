"""The league's memory (after diagram 40). A season is written down for good when its year closes, and every game of
yours gets a book, because replays stop working once the simulator changes."""
from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from typing import TYPE_CHECKING

from ..game.book import game_book, impact
from ..game.teams import Team
from .matches import FullMatch, workers
from .office import Office
from .schedule import WEEKS
from .season import ROUNDS, SEEDS, GameResult, Standings
from .season_page import LEADERS, secret, stat_line
from .talent import STARTERS, group_of, overall

if TYPE_CHECKING:
    from .league import League

# What is kept of a player's season. Everything a stat line or a record needs.
KEPT = ("games", "attempts", "completions", "pass_yards", "pass_td", "thrown_away", "carries", "rush_yards", "rush_td", "catches",
        "catch_yards", "catch_td", "tackles", "sacks", "interceptions", "broken_up", "forced", "fg_tried", "fg_made")
PLACES = ("first", "second", "third", "last")
BESTS = (("rush_yards", "rushing yards", 80), ("pass_yards", "passing yards", 220), ("catch_yards", "receiving yards", 80), ("sacks", "sacks", 2.5))


def week_name(week: int) -> str:
    return f"Week {week}" if week <= WEEKS else ROUNDS[week - WEEKS - 1]


# --- books ----------------------------------------------------------------

def _write_book(job: tuple[Team, Team, int, bool, tuple[int, int]]) -> dict | None:
    home, away, seed, playoff, score = job
    game = FullMatch().play(home, away, seed, playoff)
    return game_book(game) if tuple(game.final.score) == score else None     # None: made by an older simulator


def _job(league: League, r: GameResult) -> tuple:
    office = Office(league)
    return (office.team_in_week(r.home, r.week), office.team_in_week(r.away, r.week), r.seed, bool(r.round), (r.home_score, r.away_score))


def own_game(league: League, week: int) -> GameResult | None:
    s = league.season
    return next((r for r in s.results if r.week == week and league.mine in (r.home, r.away)), None) if s else None


def kept(league: League, r: GameResult) -> dict | None:
    """Books are filed by week, and you may have run another team then."""
    book = league.books.get(r.week)
    return book if book and book["names"] == [r.home, r.away] else None


def book_for(league: League, r: GameResult) -> dict | None:
    """Games from before there were books are played again to write one."""
    if not kept(league, r) and (book := _write_book(_job(league, r))):
        league.books[r.week] = book
    return kept(league, r)


def write_missing_books(league: League) -> None:
    """While the teams of the season are still known."""
    missing = [r for r in league.season.results if not kept(league, r) and league.mine in (r.home, r.away)]
    if missing:
        jobs = [_job(league, r) for r in missing]
        try:
            with ProcessPoolExecutor(min(workers(), len(jobs))) as pool:
                books = list(pool.map(_write_book, jobs))
        except BrokenProcessPool:       # slower, but a season is only written down once
            books = [_write_book(job) for job in jobs]
        league.books |= {r.week: book for r, book in zip(missing, books) if book}


# --- telling it -----------------------------------------------------------

def standing_after(league: League, week: int) -> Standings:
    return Standings(league.places, [r for r in league.season.results if r.week <= week], league.season.year)


def game_story(league: League, r: GameResult, book: dict | None) -> dict:
    """The headline and what it meant, from your side, as it stood after that week."""
    me, other = league.mine, r.away if r.home == league.mine else r.home
    mine, theirs = r.score_of(me)
    us, them = league.teams[me].city, league.teams[other].city
    side = 0 if r.home == me else 1
    won, margin = mine > theirs, abs(mine - theirs)
    down = book["deficit"][side if won else 1 - side] if book else 0      # how far the winner had been behind
    last = book["scoring"][-1][0] if book and book["scoring"] else ""
    late = last.startswith("Q4 ") and int(last[3:].split(":")[0]) < 2 and margin <= 7
    if mine == theirs:
        head = f"{us} and {them} tie"
    elif won:
        head = (f"{us} wins it in overtime" if r.overtime else f"{us} comes back from {down} down" if down >= 10 else
                f"{us} wins it late" if late else f"{us} hangs on" if margin <= 3 else f"{us} shuts out {them}" if theirs == 0 else
                f"{us} runs away with it" if margin >= 21 else f"{us} beats {them}")
    else:
        head = (f"{us} falls in overtime" if r.overtime else f"{us} lets a {down}-point lead slip" if down >= 10 else
                f"{them} wins it late" if late else f"{us} falls just short" if margin <= 3 else f"{us} is shut out" if mine == 0 else
                f"{us} is routed" if margin >= 21 else f"{us} loses to {them}")
    lines = []
    if r.round:
        i = ROUNDS.index(r.round)
        if i == len(ROUNDS) - 1:
            head = f"{us} wins it all" if won else f"{us} loses the championship game"
            lines.append(f"The {me} are the best team of {league.season.year}." if won else "One game short of it all.")
        else:
            lines.append(f"On to the {ROUNDS[i + 1]} round." if won and i == 0 else f"Next is the {ROUNDS[i + 1]}." if won
                         else f"The season ends in the {r.round}{' round' if i < 2 else ''}.")
    else:
        table = standing_after(league, r.week)
        rec = table.records[me]
        place = league.places[me]
        run = rec.streak
        lines.append(f"That makes it {rec.text()}, {PLACES[table.division(place).index(me)]} in the {' '.join(place)}.")
        if run and run[0] in "WL" and int(run[1:]) >= 3:
            lines.append(f"{'Wins' if run[0] == 'W' else 'Losses'} in a row: {run[1:]}.")
        meetings = [x for x in league.season.results if x.week < r.week and {x.home, x.away} == {me, other}]
        if meetings:
            before = meetings[-1].score_of(me)
            lines.append(f"The {me} won the first meeting {max(before)}-{min(before)}." if before[0] > before[1] else
                         f"The {other} had won the first meeting {max(before)}-{min(before)}." if before[0] < before[1] else "The first meeting was a tie.")
    lines += _season_bests(league, r)
    return {"headline": head, "lines": lines, "won": won, "tie": mine == theirs, "title": won and r.round == ROUNDS[-1]}


def _season_bests(league: League, r: GameResult) -> list[str]:
    """Was somebody's day the best in the league so far?"""
    out, who = [], Office(league).everybody()
    for key, words, least in BESTS:
        top, id = max(((line.get(key, 0), id) for id, line in r.stats.items()), default=(0, 0))
        if top < least or id not in who:
            continue
        others = max((line.get(key, 0) for x in league.season.results if x.week <= r.week and x is not r for line in x.stats.values()), default=0)
        if top > others and r.week > 1:
            out.append(f"{who[id].name}'s {top:.0f} {words} are the most in a game this season." if key != "sacks" else
                       f"{who[id].name}'s {top:.0f} sacks are the most in a game this season.")
    return out[:2]


def report(league: League, week: int) -> dict:
    """Everything about one of your games. Never for one whose result you have not asked for."""
    r = own_game(league, week)
    if r is None:
        raise KeyError(f"Your team has not played in week {week}.")
    if r is secret(league):
        raise KeyError("You have not seen how that game ended yet.")
    book = book_for(league, r)
    return {"week": week, "name": week_name(week), "year": league.season.year, "home": r.home, "away": r.away, "score": [r.home_score, r.away_score],
            "overtime": r.overtime, "round": r.round, "story": game_story(league, r, book), "book": _readable(book)}


def _readable(book: dict | None) -> dict | None:
    """Best players with a sentence and not a bag of numbers."""
    return book and book | {"stars": [[team, id, name, group, star_line(group, line)] for team, id, name, group, line in book["stars"]]}


def star_line(group: str, line: dict) -> str:
    from collections import Counter
    return stat_line(group, Counter(line)) or "a quiet day"


# --- the season in review ------------------------------------------------

def best_player(league: League, team: str) -> dict | None:
    """Whoever stood out most from the average starter at his position."""
    totals, usual = league.season.totals(), {}
    who = {p.id: p for t in league.teams.values() for p in t.players}
    for group, n in STARTERS.items():
        top = sorted((impact(c) for id, c in totals.items() if id in who and group_of(who[id]) == group), reverse=True)[:32 * n]
        usual[group] = sum(top) / len(top) if top else 0
    men = [(impact(totals[p.id]) / usual[group_of(p)], p.id, p) for p in league.teams[team].players
           if p.id in totals and usual[group_of(p)] > 0 and group_of(p) not in ("K", "P", "OL")]
    if not men:
        return None
    _, _, p = max(men, key=lambda x: (x[0], -x[1]))
    return {"id": p.id, "name": p.name, "group": group_of(p), "overall": round(overall(p)), "line": stat_line(group_of(p), totals[p.id])}


def how_it_ended(league: League, team: str) -> str:
    s = league.season
    last = max((r for r in s.results if r.round and team in (r.home, r.away)), key=lambda r: r.week, default=None)
    if s.champion == team:
        return "Champions"
    if last is None:
        return "Missed the playoffs"
    other = last.away if last.home == team else last.home
    return f"Lost to the {other} in the {last.round}{' round' if ROUNDS.index(last.round) < 2 else ''}"


def defining_game(league: League) -> dict | None:
    """The last playoff game, or else the one that turned the most."""
    mine = [r for r in league.season.results if league.mine in (r.home, r.away)]
    if not mine:
        return None
    def weight(r: GameResult) -> tuple:
        book = kept(league, r)
        side = 0 if r.home_score > r.away_score else 1
        return (r.week if r.round else 0, (book["deficit"][side] if book else 0) + (8 if r.overtime else 0) - abs(r.home_score - r.away_score) / 2)
    r = max(mine, key=weight)
    a, b = r.score_of(league.mine)
    return {"week": r.week, "name": week_name(r.week), "opponent": r.away if r.home == league.mine else r.home, "score": [a, b],
            "headline": game_story(league, r, kept(league, r))["headline"]}


def review(league: League) -> dict:
    """Your season. Only once it is over and nothing is hidden."""
    s, me, year = league.season, league.mine, league.season.year
    table = s.standings(league.places)
    rec, place = table.records[me], league.places[me]
    ranked = lambda key: sorted(table.records.values(), key=key).index(rec) + 1
    who = Office(league).everybody()
    path = [[r.round, r.away if r.home == s.champion else r.home, *r.score_of(s.champion), r.overtime] for r in s.results
            if r.round and s.champion in (r.home, r.away)]
    return {"year": year, "team": me, "record": rec.text(), "place": f"{PLACES[table.division(place).index(me)]} in the {' '.join(place)}",
            "ending": how_it_ended(league, me), "scored": rec.scored, "allowed": rec.allowed,
            "offense_rank": ranked(lambda r: -r.scored), "defense_rank": ranked(lambda r: r.allowed),
            "best": best_player(league, me), "game": defining_game(league), "champion": s.champion, "path": path,
            "weapons": [[who[id].name, group_of(who[id]), team.name, what, why] for id, (y, what, why) in league.earned.items() if y == year and id in who
                        and (team := Office(league).owner(who[id]))],
            "moves": [m[2] for m in league.news if m[0] == year and me in m[3] and " earns " not in m[2]][-14:]}


# --- the archive ----------------------------------------------------------

def archive(league: League, books: bool = True) -> dict | None:
    """Writes the season down. Called while everybody is still on his team; once a year."""
    s = league.season
    if s is None or not s.over or any(h["year"] == s.year for h in league.history):
        return None
    if league.mine and books:
        write_missing_books(league)
    table, totals = s.standings(league.places), s.totals()
    office = Office(league)
    team_of = {p.id: t.name for t in league.teams.values() for p in t.players}
    who = office.everybody()
    leaders = []
    for title, key in LEADERS:
        best = sorted(((c[key], id) for id, c in totals.items() if c[key] and id in who), key=lambda x: (-x[0], x[1]))[:5]
        leaders.append([title, [[who[id].name, team_of.get(id, ""), round(v), id] for v, id in best]])
    games = []
    for r in s.results:
        if league.mine in (r.home, r.away):
            book = kept(league, r)
            games.append({"week": r.week, "name": week_name(r.week), "home": r.home, "away": r.away, "score": [r.home_score, r.away_score],
                          "overtime": r.overtime, "round": r.round, "year": s.year, "story": game_story(league, r, book), "book": _readable(book)})
    out = {
        "year": s.year, "mine": league.mine, "champion": s.champion,
        "records": {t: [r.text(), r.scored, r.allowed] for t, r in table.records.items()},
        "divisions": [[*place, teams] for place, teams in table.divisions().items()],
        "seeds": {c: table.seeds(c)[:SEEDS] for c in dict.fromkeys(c for c, _ in league.places.values())},
        "results": [[r.week, r.home, r.away, r.home_score, r.away_score, r.overtime, r.round] for r in s.results],
        "leaders": leaders, "review": review(league) if league.mine else None, "games": games,
        "players": {id: [who[id].name, group_of(who[id]), round(overall(who[id])), who[id].age, team_of.get(id, ""),
                         {k: round(c[k], 1) for k in KEPT if c[k]}] for id, c in totals.items() if id in who}}
    players = out.pop("players")
    out = json.loads(json.dumps(out)) | {"players": {id: [*man[:5], man[5]] for id, man in players.items()}}      # as it will be loaded
    league.history.append(out)
    league.books = {}
    return out


def career(league: League, id: int) -> list[list]:
    """[year, team, rating, what he did] for each season on record."""
    from collections import Counter
    out = []
    for h in league.history:
        if man := h["players"].get(id):
            name, group, rating, age, team, line = man
            out.append([h["year"], team, rating, stat_line(group, Counter(line)) or f"{line.get('games', 0):.0f} games"])
    return out


def timeline(league: League, name: str, count: int = 10) -> list[list]:
    """What the news said about him, newest first. Nobody shares a name."""
    return [[y, week, text] for y, week, text, _ in reversed(league.news) if f" {name} (" in text or text.endswith(f" {name}.")][:count]
