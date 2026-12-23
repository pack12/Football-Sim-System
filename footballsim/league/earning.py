"""Weapons are earned (after diagram 7). Each has one feat that belongs to it. When a season ends, the best
player at that feat who has no Weapon yet gets it, if he also reached the mark. Every team is judged the same."""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from ..engine.players import Player
from ..engine.weapons import CATALOG
from ..game.deeds import DEEDS
from .office import Office
from .schedule import WEEKS
from .season import GameResult, Season
from .talent import depth_chart, group_of, overall

if TYPE_CHECKING:
    from .league import League

LEAST_WEEKS = 8         # with fewer weeks on record nobody can be judged
ORDER = ("legendary", "epic", "rare")


@dataclass(frozen=True)
class Feat:
    weapon: str
    what: str                               # "tackles broken with power"
    mark: float                             # over a whole season
    value: Callable[[Counter], float]
    rate: bool = False                      # an average or a share, which does not grow with the weeks
    tries: Callable[[Counter], float] | None = None
    least: float = 0.0                      # tries needed over a season, for rates

    @property
    def positions(self) -> tuple[str, ...]:
        return CATALOG.weapons[self.weapon].positions

    def text(self, value: float) -> str:
        return f"{value:.1f}{'%' if '%' in self.what else ''}" if self.rate else f"{value:,.0f}"

    @property
    def goal(self) -> str:
        return f"{self.text(self.mark)} {self.what.lstrip('% ')}"


def _sum(*names: str) -> Callable[[Counter], float]:
    return lambda c: sum(c[n] for n in names)


def _share(good: Callable[[Counter], float], tries: str) -> Callable[[Counter], float]:
    return lambda c: 100 * good(c) / c[tries] if c[tries] else 0.0


def _per_throw(c: Counter) -> float:
    """Yards, with a touchdown worth 20 more, an interception 45 less, and sacks taken off."""
    return (c["pass_yards"] + 20 * c["pass_td"] - 45 * c["thrown_away"] - c["sack_yards"]) / c["pass_tries"] if c["pass_tries"] else 0.0


# The marks come from full simulated seasons, and are set so that about three players a year reach one.
FEATS = {f.weapon: f for f in [
    Feat("Bullet Time", "yards a throw, counting touchdowns, interceptions and sacks", 10.2, _per_throw, True, _sum("pass_tries"), 350),
    Feat("Houdini", "tackles slipped by a quarterback", 27, _sum("escapes")),
    Feat("Cannon", "completions thrown 20 yards or more downfield", 29, _sum("deep")),
    Feat("Ice Veins", "touchdown passes late in close games", 6, _sum("late_td")),
    Feat("Freight Train", "tackles broken with power", 102, _sum("powered")),
    Feat("Ankle Breaker", "tacklers made to miss with a move", 73, _sum("juked")),
    Feat("Ghost", "yards against zone defenses", 2550, _sum("zone_yards")),
    Feat("Moon Boots", "catches with a defender on him", 22, _sum("contested")),
    Feat("Jet Fuel", "catches of 40 yards or more", 14, _sum("long")),
    Feat("Domino", "% of run blocks held one-on-one", 68, _share(lambda c: c["run_blocks"] - c["shed"], "run_blocks"), True, _sum("run_blocks"), 170),
    Feat("Brick Wall", "% of pass blocks held one-on-one", 97, _share(lambda c: c["pass_blocks"] - c["beaten"], "pass_blocks"), True, _sum("pass_blocks"), 400),
    Feat("Game Wrecker", "times he got to the quarterback in time to hurry him", 77, _sum("pressures")),
    Feat("Black Hole", "runs stopped for two yards or less", 46, _sum("stuffs")),
    Feat("No Fly Zone", "passes batted down at the line", 5, _sum("batted")),
    Feat("Missile", "sacks by a linebacker", 18, _sum("sacks")),
    Feat("Mind Reader", "runs stopped for two yards or less", 34, _sum("stuffs")),
    Feat("Puppet Master", "plays that hurt the offense", 68, _sum("interceptions", "broken_up", "sacks", "forced", "stuffs")),
    Feat("Phantom", "passes intercepted or broken up", 63, _sum("interceptions", "broken_up")),
    Feat("Ball Magnet", "interceptions", 11, _sum("interceptions")),
    Feat("Eraser", "passes broken up", 48, _sum("broken_up")),
    Feat("Heat Seeker", "passes intercepted or broken up", 35, _sum("interceptions", "broken_up")),
    Feat("Thunderstrike", "fumbles forced", 10, _sum("forced")),
]}


def weeks_on_record(season: Season, without: GameResult | None = None) -> int:
    """Weeks played before these statistics were kept do not count for or against anybody."""
    known = {r.week for r in season.results if not r.round and r is not without
             and any(k in line for line in r.stats.values() for k in DEEDS)}
    return len(known)


@dataclass(frozen=True)
class Standing:
    player: Player
    team: str
    value: float
    pace: float         # what it comes to by the end of the season
    mark: float         # what he needs, less if weeks are missing


def race(league: League, without: GameResult | None = None) -> dict[str, list[Standing]]:
    """Who is after each Weapon, best first. Only players of a team, and only those who have none yet."""
    season = league.season
    if season is None or season.year != league.year:
        return {}
    weeks = weeks_on_record(season, without)
    if not weeks:
        return {}
    played = min(WEEKS, season.week - 1)
    share = min(1.0, (weeks + WEEKS - played) / WEEKS)       # of a season that will be on record by the end
    totals = season.totals(without)
    # He shed nothing and gained nothing in weeks without a record, but the box score did count those.
    if weeks < played:
        kept = {r.week for r in season.results if not r.round and any(k in line for line in r.stats.values() for k in DEEDS)}
        part = Season(season.year, season.schedule, [r for r in season.results if r.week in kept])
        totals = part.totals(without)
    out: dict[str, list[Standing]] = {name: [] for name in FEATS}
    for team in league.teams.values():
        for p in team.players:
            if p.weapon or p.id not in totals:
                continue
            c = totals[p.id]
            for f in FEATS.values():
                if group_of(p) not in f.positions or f.tries and f.tries(c) < f.least * weeks / WEEKS:
                    continue
                if (value := f.value(c)) > 0:
                    pace = value if f.rate else value * share * WEEKS / weeks
                    out[f.weapon].append(Standing(p, team.name, value, pace, f.mark if f.rate else f.mark * share))
    for men in out.values():
        men.sort(key=lambda s: (-s.value, -overall(s.player), s.player.id))
    return out


def award(league: League) -> list[str]:
    """Once a year, when the season is over. Returns what to tell everybody."""
    season = league.season
    if season is None or not season.over or season.year != league.year or league.award_year == league.year:
        return []
    league.award_year = league.year
    if weeks_on_record(season) < LEAST_WEEKS:
        return []
    said, given = [], set()
    standings = race(league)
    for rarity in ORDER:
        for name, f in FEATS.items():
            if CATALOG.weapons[name].rarity != rarity:
                continue
            best = next((s for s in standings.get(name, []) if s.player.id not in given), None)
            if best is None or best.value < best.mark - 1e-9:
                continue
            given.add(best.player.id)
            _give(league, best.team, best.player, name)
            why = f"{f.text(best.value)} {f.what.lstrip('% ')}"
            league.earned[best.player.id] = [league.year, name, why]
            text = f"{group_of(best.player)} {best.player.name} ({overall(best.player):.0f}) of the {best.team} earns a Weapon, {name}: {why}."
            Office(league).tell(text, best.team)
            said.append(text)
    return said


def _give(league: League, team: str, player: Player, weapon: str) -> None:
    t = league.teams[team]
    t.players = [replace(p, weapon=weapon) if p.id == player.id else p for p in t.players]
    t.roster = depth_chart(t.players)
    t.condition = {}
    t.__post_init__()


def chasing(league: League, team: str, without: GameResult | None = None, count: int = 5) -> list[tuple[str, Standing, int]]:
    """(Weapon, player, place in the league) for the men on a team who are closest. One line for each man."""
    best: dict[int, tuple[float, str, Standing, int]] = {}
    for name, men in race(league, without).items():
        for place, s in enumerate(men, 1):
            if s.team == team:
                near = s.pace / s.mark if not FEATS[name].rate else 1 - 15 * (1 - s.pace / s.mark)
                if s.player.id not in best or near > best[s.player.id][0]:
                    best[s.player.id] = near, name, s, place
    return [(name, s, place) for near, name, s, place in sorted(best.values(), key=lambda x: -x[0])[:count] if near > 0.6]
