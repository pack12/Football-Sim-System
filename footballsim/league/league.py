"""The league: 32 teams, who is on them, and which one is yours."""
from __future__ import annotations

import json
import random
from collections import defaultdict
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from statistics import mean

from ..engine import players as engine_players
from ..engine.players import Body, Player, Position, Ratings
from ..game.coach import Coach, CoachPersonality, CoachPhilosophy, CoachSkill, make_coach
from ..game.teams import DEFENSE, OFFENSE, Team
from .arming import arm
from .gms import GeneralManager, GMPersonality, GMSkill, make_gm
from .market import Bid, FreeAgencyMarket, open_books
from .money import Contract, ContractYear, SalaryCap
from .names import TEAMS, name_maker
from .schedule import Fixture
from .season import GameResult, Season, start_season
from .talent import (AVERAGE, CARRIED, NUMBERS, STARTERS, Shape, create_player, depth_chart, group_of, overall,
                     problems, shift)
from .viewing import kept_viewing, usual

VERSION = 4
FREE_AGENTS = 200       # how many are without a team when a league begins


@dataclass
class League:
    seed: int
    year: int
    teams: dict[str, Team]                  # by nickname
    places: dict[str, tuple[str, str]]      # nickname -> (conference, division)
    mine: str | None = None
    # What a player could become. Nobody in the game is ever shown this (design rule 8).
    potential: dict[int, float] = field(default_factory=dict)
    season: Season | None = None
    champions: list[tuple[int, str]] = field(default_factory=list)      # year, team
    earned: dict[int, list] = field(default_factory=dict)               # player -> [year, Weapon, for what]
    history: list[dict] = field(default_factory=list)                   # finished seasons, see history.py
    books: dict[int, dict] = field(default_factory=dict)                # your games this season, by week
    award_year: int = 0                                                 # the last season that was judged
    # The front office side.
    contracts: dict[int, Contract] = field(default_factory=dict)        # by player id
    caps: dict[str, SalaryCap] = field(default_factory=dict)
    gms: dict[str, GeneralManager] = field(default_factory=dict)        # you replace the one of your team
    free_agents: list[Player] = field(default_factory=list)
    old_teams: dict[int, str] = field(default_factory=dict)             # where this spring's free agents were
    price_level: float = 1.0
    market: FreeAgencyMarket | None = None                              # only in the spring
    talks: dict[int, tuple[int, int]] = field(default_factory=dict)     # player -> (year, tries left)
    released: dict[int, tuple[int, str]] = field(default_factory=dict)  # player -> (year, by whom)
    inbox: list[dict] = field(default_factory=list)                     # trades offered to you this week
    news: list[list] = field(default_factory=list)                      # year, week, what happened, teams
    lineups: dict[str, list] = field(default_factory=dict)              # who was on a team until which week
    viewing: dict[str, str] = field(default_factory=usual)              # how you like to watch, see viewing.py

    def find(self, name: str) -> Team:
        """By nickname, city or both, in any case."""
        want = name.strip().lower()
        for team in self.teams.values():
            if want in (team.name.lower(), team.city.lower(), team.full_name.lower()):
                return team
        close = [t.full_name for t in self.teams.values() if want and want in t.full_name.lower()]
        if len(close) == 1:
            return next(t for t in self.teams.values() if t.full_name == close[0])
        raise KeyError(f"no team called {name!r}" + (f"; did you mean {' or '.join(close)}?" if close else ""))

    def pick(self, name: str) -> Team:
        team = self.find(name)
        self.mine = team.name
        return team

    def strength(self, team: Team) -> tuple[float, float]:
        """Average starter on offense and on defense."""
        return tuple(mean(overall(team.roster[id]) if id in team.roster else 40.0 for id in side) for side in (OFFENSE, DEFENSE))

    def start_season(self) -> Season:
        """The first one, or the next one."""
        if self.season is None:
            order = {n: sum(self.strength(t)) for n, t in self.teams.items()}
        else:
            order = {t: -i for teams in self.season.standings(self.places).divisions().values() for i, t in enumerate(teams)}
            from .history import archive
            archive(self, books=False)      # normally done when the year closed; this is for leagues already past that
            self.close_year()
        self.season = start_season(self.places, self.year, self.seed, order.get)
        return self.season

    def walk_on(self, group: str) -> Player:
        """Somebody from outside the league, for when nobody in it is left to sign."""
        known = [p for men in (*(t.players for t in self.teams.values()), self.free_agents) for p in men]
        id = max(p.id for p in known) + 1
        rng, names = random.Random(f"walk-on-{self.seed}-{id}"), {p.name for p in known}
        name = next(n for n in iter(name_maker(rng), None) if n not in names)
        p = replace(create_player(group, rng.gauss(-20, 3), name, rng.randint(23, 27), rng), id=id, number=0)
        self.free_agents.append(p)
        self.potential[id] = round(overall(p), 1)
        return p

    def close_year(self) -> None:
        if self.season and self.season.year == self.year:
            self.champions.append((self.season.year, self.season.champion))
            self.year += 1

    # --- saving -----------------------------------------------------------

    def save(self, path: Path) -> None:
        data = {
            "version": VERSION, "seed": self.seed, "year": self.year, "mine": self.mine, "potential": self.potential,
            "champions": self.champions, "season": pack_season(self.season) if self.season else None,
            "contracts": {id: [c.first, [[y.salary, y.guaranteed, y.bonus_share] for y in c.years], c.joined_year, c.joined]
                          for id, c in self.contracts.items()},
            "caps": {t: asdict(c) for t, c in self.caps.items()}, "gms": {t: asdict(g) for t, g in self.gms.items()},
            "free_agents": [pack(p) for p in self.free_agents], "old_teams": self.old_teams, "price_level": self.price_level,
            "market": asdict(self.market) if self.market else None, "talks": self.talks, "released": self.released, "inbox": self.inbox,
            "news": self.news, "lineups": self.lineups, "earned": self.earned, "award_year": self.award_year,
            "history": self.history, "books": self.books, "viewing": self.viewing,
            "teams": [{"name": t.name, "city": t.city, "colors": t.colors, "place": self.places[t.name],
                       "coach": asdict(t.coach), "players": [pack(p) for p in t.players]} for t in self.teams.values()]}
        path.parent.mkdir(parents=True, exist_ok=True)
        # Written next to it first, so a crash cannot leave half a league behind.
        draft = path.with_suffix(".tmp")
        draft.write_text(json.dumps(data), encoding="utf-8")
        draft.replace(path)

    @staticmethod
    def load(path: Path) -> League:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data["version"] not in (1, 2, 3, VERSION):
            raise ValueError(f"{path} was made by a different version of the game")
        teams, places = {}, {}
        for t in data["teams"]:
            c = t["coach"]
            philosophy = c["philosophy"] | {"favorite_concepts": tuple(c["philosophy"]["favorite_concepts"])}
            coach = Coach(c["name"], CoachSkill(**c["skill"]), CoachPhilosophy(**philosophy),
                          CoachPersonality(**c["personality"]))
            men = [unpack(p) for p in t["players"]]
            teams[t["name"]] = Team(t["name"], coach, depth_chart(men), city=t["city"], colors=tuple(t["colors"]),
                                    players=men)
            places[t["name"]] = tuple(t["place"])
        if data["version"] == 1:        # from before there were Weapons
            arm(teams, data["seed"])
        season = None
        if s := data.get("season"):
            season = Season(s["year"], [Fixture(**f) for f in s["schedule"]],
                            [GameResult(**r | {"stats": {int(k): v for k, v in r["stats"].items()}}) for r in s["results"]], s["unseen"])
        ids = lambda d: {int(k): v for k, v in d.items()}
        league = League(data["seed"], data["year"], teams, places, data["mine"], ids(data["potential"]), season,
                        [tuple(c) for c in data.get("champions", [])])
        league.viewing = kept_viewing(data.get("viewing"))
        if data["version"] < 4:         # from before there was money
            open_front_offices(league)
            return league
        league.contracts = {id: Contract(first, [ContractYear(*y) for y in years], *joined)
                            for id, (first, years, *joined) in ids(data["contracts"]).items()}
        league.caps = {t: SalaryCap(c["rollover"], ids(c["dead"])) for t, c in data["caps"].items()}
        league.gms = {t: GeneralManager(g["name"], GMSkill(**g["skill"]), GMPersonality(**g["personality"]))
                      for t, g in data["gms"].items()}
        league.free_agents = [unpack(p) for p in data["free_agents"]]
        league.old_teams, league.price_level = ids(data["old_teams"]), data["price_level"]
        if m := data["market"]:
            league.market = FreeAgencyMarket(m["round"], [Bid(**b) for b in m["bids"]])
        league.talks = {k: tuple(v) for k, v in ids(data["talks"]).items()}
        league.released = {k: tuple(v) for k, v in ids(data["released"]).items()}
        # Leagues from before Weapons could be earned have neither.
        league.earned, league.award_year = ids(data.get("earned", {})), data.get("award_year", 0)
        league.history = [h | {"players": ids(h["players"])} for h in data.get("history", [])]
        league.books = ids(data.get("books", {}))
        league.inbox, league.news, league.lineups = data["inbox"], data["news"], data["lineups"]
        return league


def pack_season(season: Season) -> dict:
    data = asdict(season)
    for r in data["results"]:
        del r["book"]
    return data


def pack(p: Player) -> dict:
    return asdict(p) | {"position": p.position.value, "habits": type(p.tendencies).__name__}


def unpack(d: dict) -> Player:
    d = dict(d)
    habits = getattr(engine_players, d.pop("habits"))
    return Player(**d | {"position": Position(d["position"]), "ratings": Ratings(**d["ratings"]),
                         "body": Body(**d["body"]), "tendencies": habits(**d["tendencies"])})


# --- making one -----------------------------------------------------------

def new_league(seed: int, year: int = 2026, shape: Shape = Shape()) -> League:
    rng = random.Random(f"league-{seed}")
    name = name_maker(rng)
    rosters: dict[str, list[tuple[str, Player]]] = {}
    next_id = 1
    for _, _, _, nickname, *_ in TEAMS:
        whole = rng.gauss(0, shape.team)
        units = {"offense": rng.gauss(0, shape.unit), "defense": rng.gauss(0, shape.unit)}
        men = []
        for group, count in CARRIED.items():
            side = "offense" if group in ("QB", "RB", "WR", "TE", "OL", "K") else "defense"
            for depth in range(count):
                behind = depth - STARTERS[group]
                talent = whole + units[side] + rng.gauss(0, shape.player) - (0 if behind < 0 else 6 + 2.0 * behind)
                if rng.random() < shape.star:
                    talent += 5 + abs(rng.gauss(0, 6))
                man = create_player(group, talent, name(), age_of(group, rng), rng)
                men.append((group, replace(man, id=next_id)))
                next_id += 1
        rosters[nickname] = men
    level(rosters)
    teams, places, potential = {}, {}, {}
    for conference, division, city, nickname, *colors in TEAMS:
        men = number([p for _, p in rosters[nickname]], rng)
        for p in men:
            room = max(0.0, 27 - p.age) * abs(rng.gauss(0, 1.6))
            potential[p.id] = round(min(99.0, overall(p) + room), 1)
        teams[nickname] = Team(nickname, make_coach(name(), rng), depth_chart(men), city=city, colors=tuple(colors),
                               players=men)
        places[nickname] = (conference, division)
    arm(teams, seed)
    league = League(seed, year, teams, places, potential=potential)
    open_front_offices(league)
    return league


def open_front_offices(league: League) -> None:
    """Contracts, general managers and free agents, for a league that has none. Rosters stay as they are."""
    rng = random.Random(f"front-offices-{league.seed}")
    taken = {p.name for t in league.teams.values() for p in t.players} | {t.coach.name for t in league.teams.values()}
    fresh = name_maker(rng)
    name = lambda: next(n for n in iter(fresh, None) if n not in taken)
    league.gms = {t: make_gm(name(), rng) for t in league.teams}
    league.caps = {t: SalaryCap() for t in league.teams}
    open_books(league)
    next_id = max(p.id for t in league.teams.values() for p in t.players) + 1
    share = FREE_AGENTS / sum(CARRIED.values())
    for group, count in CARRIED.items():
        for _ in range(max(4, round(count * share))):
            p = replace(create_player(group, rng.gauss(-17, 4), name(), max(23, age_of(group, rng)), rng), id=next_id, number=0)
            league.free_agents.append(p)
            league.potential[p.id] = round(min(99.0, overall(p) + max(0, 27 - p.age) * abs(rng.gauss(0, 1.6))), 1)
            next_id += 1


def age_of(group: str, rng: random.Random) -> int:
    older = {"QB": 2, "K": 4, "P": 4, "OL": 0.7, "RB": -1}.get(group, 0)
    return max(21, min(41, round(22 + older / 2 + rng.gammavariate(2.0, 2.1 + older / 3))))


def level(rosters: dict[str, list[tuple[str, Player]]]) -> None:
    """Coaches start their best men, so starters come out better than the average man meant to start.
    Move each group so that an average starter in this league is what the engine was tuned for."""
    off: dict[str, list[float]] = defaultdict(list)
    for men in rosters.values():
        by_group: dict[str, list[float]] = defaultdict(list)
        for group, p in men:
            by_group[group].append(overall(p))
        for group, values in by_group.items():
            off[group] += sorted(values, reverse=True)[:STARTERS[group]]
    move = {group: AVERAGE - mean(values) for group, values in off.items()}
    for team, men in rosters.items():
        rosters[team] = [(group, shift(p, move[group])) for group, p in men]


def number(men: list[Player], rng: random.Random) -> list[Player]:
    """Jersey numbers, no two alike on a team. The best players choose first."""
    taken: set[int] = set()
    out = {}
    for p in sorted(men, key=overall, reverse=True):
        low, high = NUMBERS[group_of(p)]
        free = [n for n in range(low, high + 1) if n not in taken] or [n for n in range(1, 100) if n not in taken]
        out[p.id] = rng.choice(free)
        taken.add(out[p.id])
    return [replace(p, number=out[p.id]) for p in men]


def check(league: League) -> list[str]:
    """Every team has to be able to play."""
    return [f"{t.name}: {what}" for t in league.teams.values() for what in problems(t.players)]
