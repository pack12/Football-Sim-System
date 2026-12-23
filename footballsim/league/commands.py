"""`python -m footballsim league`, `roster`, `watch`, `season` and `next`. What a GM does is in gm_commands."""
from __future__ import annotations

import random
from pathlib import Path

from ..game.box_score import box_score, describe
from ..game.simulator import GameSimulator
from ..game.teams import DEFENSE, OFFENSE, Team
from ..game_viewer import write_game
from . import gm_commands
from .earning import FEATS, race
from .history import own_game, report
from .league import League, new_league
from .market import play_round
from .money import RULES, cash
from .office import Office
from .matches import play_week
from .page import describe_coach, write_league
from .saves import Saves
from .schedule import WEEKS
from .season import ROUNDS
from .season_page import secret
from .talent import group_of, overall
from .turns import open_spring, past_game, play_a_week, take_over, week_name

PAGE = Path("league.html")


def run(args) -> str | None:
    """Returns an error message, or None."""
    try:
        return {"league": show_league, "roster": show_roster, "watch": watch, "season": show_season,
                "next": play_next, "weapons": show_weapons, "report": show_report, "history": show_history, "saves": show_saves}.get(args.command, front_office)(args)
    except KeyError as problem:
        return str(problem.args[0])


def open_league(path: Path) -> League:
    if not path.exists():
        raise KeyError("There is no league yet. Make one with: python3 -m footballsim league --new")
    return League.load(path)


def my_team(league: League) -> Team:
    if league.mine is None:
        raise KeyError('You have not picked a team. Pick one with: python3 -m footballsim league --pick "Boston"')
    return league.teams[league.mine]


def front_office(args) -> None:
    league = open_league(args.file)
    my_team(league)
    if gm_commands.run(league, args):
        league.save(args.file)
    write_league(league, PAGE)


def put_aside(file: Path) -> Path | None:
    """Keeps a league that is about to be replaced."""
    if not file.exists():
        return None
    n = 1
    while (old := file.with_name(f"{file.stem}-old-{n}.json")).exists():
        n += 1
    file.rename(old)
    return old


def show_league(args) -> None:
    if args.new:
        if old := put_aside(args.file):
            print(f"Your last league is now {old}")
        league = new_league(args.seed if args.seed is not None else random.randrange(1_000_000))
    else:
        league = open_league(args.file)
    if args.pick:
        take_over(league, args.pick)
    if args.new or args.pick or args.command == "league":      # an old file is saved with what it was missing
        league.save(args.file)
    ranked = sorted(league.teams.values(), key=lambda t: -sum(league.strength(t)))
    print(f"{'':<4}{'':<26}{'':<16}{'offense':>8}{'defense':>9}  weapons")
    for i, t in enumerate(ranked, 1):
        offense, defense = league.strength(t)
        print(f"{i:>2}. {t.full_name:<26}{' '.join(league.places[t.name]):<16}{offense:>8.0f}{defense:>9.0f}  "
              + ', '.join(p.weapon for p in t.players if p.weapon)
              + ("   <- yours" if t.name == league.mine else ""))
    write_league(league, PAGE)
    print(f"\nWrote {PAGE}, with every roster.")
    if league.mine is None:
        print('Pick your team with: python3 -m footballsim league --pick "Boston"')


def show_roster(args) -> None:
    league = open_league(args.file)
    team = league.find(args.team) if args.team else my_team(league)
    print(f"{team.full_name}. Coach {team.coach.name}: {describe_coach(team.coach)}.\n")
    spots = {team.roster[id].id: id for id in (*OFFENSE, *DEFENSE, "K", "P") if id in team.roster}
    for title, men in (("Starters", [team.roster[id] for id in spots.values()]),
                       ("Bench", sorted((p for p in team.players if p.id not in spots), key=overall, reverse=True))):
        print(f"{title:<30}{'no.':>5}{'age':>5}{'rating':>8}{'cap':>9}{'until':>7}")
        for p in men:
            deal = league.contracts[p.id]
            print(f"  {spots.get(p.id, group_of(p)):<6}{p.name:<22}{p.number:>5}{p.age:>5}{overall(p):>8.0f}{cash(deal.cap_hit(league.year)):>9}{deal.last:>7}"
                  + (f"   {p.weapon}" if p.weapon else ""))


def record(league: League, team: str) -> str:
    return league.season.standings(league.places, secret(league)).records[team].text()


def tell(league: League, r) -> str:
    text = f"{league.teams[r.away].full_name} {r.away_score}, {league.teams[r.home].full_name} {r.home_score}"
    return text + (" (overtime)" if r.overtime else "")


def show_season(args) -> None:
    league = open_league(args.file)
    mine = my_team(league)
    if league.season is None:
        league.start_season()
    elif args.again:
        if not league.season.over:
            raise KeyError("This season is not over yet. Play on with: python3 -m footballsim next")
        if last := secret(league):
            print(tell(league, last) + "\n")
        open_spring(league)
        print(f"The {league.season.champion} were the {league.season.year} champions. It is now the spring of {league.year}.\n")
    if league.market:
        league.save(args.file)
        write_league(league, PAGE)
        spring(league)
        return
    season = league.season
    if args.spoil and (last := secret(league)):
        print(tell(league, last) + "\n")
        season.unseen = None
    league.save(args.file)
    write_league(league, PAGE)
    place = league.places[mine.name]
    table = season.standings(league.places, secret(league))
    print(f"{season.year} season, {' '.join(place)}")
    for t in table.division(place):
        r = table.records[t]
        print(f"  {league.teams[t].full_name:<26}{r.text():>7}{r.scored:>6}-{r.allowed:<5}{'<- yours' if t == mine.name else ''}")
    print()
    if season.over and not secret(league):
        print(f"The {league.teams[season.champion].full_name} are the champions.")
        print(last_chance(league))
    else:
        print(coming_up(league))
    print(f"Everything else is in {PAGE}")


def last_chance(league: League) -> str:
    """Before the old year closes."""
    ending = sorted((p for p in league.teams[league.mine].players if league.contracts[p.id].last == league.year),
                    key=lambda p: -overall(p))
    text = ""
    if ending:
        text = (f"{len(ending)} of your deals end now. The best: "
                + ", ".join(f"{group_of(p)} {p.name} ({overall(p):.0f})" for p in ending[:6]) + ".\n"
                "Keep who you want with `python3 -m footballsim offer \"NAME\"` first. The others become free agents.\n")
    return text + "Then start the next year with: python3 -m footballsim season --again"


def spring(league: League) -> None:
    """What there is to do between seasons."""
    office, me = Office(league), league.teams[league.mine]
    print(f"Free agency, round {league.market.round} of {RULES.market_rounds}. {len(league.free_agents)} players are looking for a team.")
    print(f"You have {len(me.players)} players and {cash(office.space(me.name))} of cap space.")
    if thin := gm_commands.needs(league):
        print(f"You are short or thin at {thin}.")
    who = office.everybody()
    for b in league.market.bids:
        print(f"  Your offer to {who[b.player].name}: {b.offer.text()}.")
    show_inbox(league)
    print("See who is available with: python3 -m footballsim free-agents\n"
          "When your offers are in:  python3 -m footballsim next")


def show_inbox(league: League) -> None:
    if offers := gm_commands.describe_inbox(league):
        print("\nTrades offered to you, good until you play on:")
        print("\n".join("  " + o for o in offers) + "\nLook closer with: python3 -m footballsim accept 1")


def coming_up(league: League) -> str:
    season, me = league.season, league.mine
    if season.over:
        return "The season is over. python3 -m footballsim season --spoil tells you how it ended."
    f = next((f for f in season.fixtures(season.week) if me in (f.home, f.away)), None)
    when = week_name(season.week).replace("Week", "week")
    if f is None:
        return f"Next is {when}. You do not play" + (", but the rest of the league does." if season.week <= WEEKS else ".")
    other = f.away if f.home == me else f.home
    where = "against" if f.home == me else "at"
    if f.round == ROUNDS[-1]:
        where = "against"
    return f"Next is {when}, {where} the {league.teams[other].full_name} ({record(league, other)})."


def show_report(args) -> None:
    """One of your games in words. Asking for the last one gives its result away, so that takes --spoil."""
    league = open_league(args.file)
    mine = my_team(league)
    played = [r.week for r in league.season.results if mine.name in (r.home, r.away)] if league.season else []
    if not played:
        raise KeyError("You have not played a game yet.")
    week = args.week or max(played)
    if (hidden := secret(league)) and own_game(league, week) is hidden:
        if not args.spoil:
            raise KeyError("You have not seen that game yet. Watch it, or add --spoil to hear how it ended.")
        league.season.unseen = None
    r = report(league, week)
    league.save(args.file)
    print_report(r)


def print_report(r: dict) -> None:
    print(f"{r['name']}, {r['year']}\n{r['away']} {r['score'][1]}, {r['home']} {r['score'][0]}{' (overtime)' if r['overtime'] else ''}\n")
    print(r["story"]["headline"] + ". " + " ".join(r["story"]["lines"]))
    if book := r["book"]:
        if t := book["turning"]:
            print(f"\nThe play that mattered most, {t['when']}: {t['text']}. The {t['team']} went from a {t['before']}% to a {t['after']}% chance to win.")
        print("\nScoring")
        for when, team, text, home, away in book["scoring"]:
            print(f"  {when:<9}{away:>3}-{home:<3} {text}")
        print("\nBest on the day")
        for team, _, name, group, line in book["stars"]:
            print(f"  {group:<5}{name} ({team}): {line}")


def show_saves(args) -> None:
    saves = Saves(args.file.parent)
    playing = args.file
    if args.copy:
        print(f"The copy is called {saves.copy(args.copy).stem}.\n")
    if args.load:
        playing = saves.path(args.load)
        League.load(playing)            # complains now, not later
        saves.choose(playing)
    if not (known := saves.all(playing)):
        raise KeyError("There is no save yet. Make one with: python3 -m footballsim play")
    for s in known:
        about = s.get("broken") or ", ".join(x for x in (s["team"] or "no team yet", f"{s['year']}, {s['when']}", s["record"]) if x)
        print(f"{'>' if s['current'] else ' '} {s['name']:<{max(len(k['name']) for k in known)}}  {about}")
    print('\nThe one marked > is being played. Load another with: python3 -m footballsim saves --load "NAME"')


def show_history(args) -> None:
    league = open_league(args.file)
    if not league.history:
        raise KeyError("No season is on record yet. Each one is written down when its offseason starts.")
    if args.year is None:
        for h in reversed(league.history):
            mine = f"   {h['mine']}: {h['review']['record']}, {h['review']['ending'][0].lower() + h['review']['ending'][1:]}" if h["review"] else ""
            print(f"{h['year']}  Champions: {league.teams[h['champion']].full_name}{mine}")
        print("\nMore about one year with: python3 -m footballsim history " + str(league.history[-1]["year"]))
        return
    h = next((h for h in league.history if h["year"] == args.year), None)
    if h is None:
        raise KeyError(f"There is no record of {args.year}.")
    print(f"{h['year']}. Champions: {league.teams[h['champion']].full_name}\n")
    for conference, division, teams in h["divisions"]:
        print(f"{conference} {division}: " + ", ".join(f"{t} {h['records'][t][0]}" for t in teams))
    print("\nLeaders")
    for title, men in h["leaders"]:
        if men:
            print(f"  {title}: {men[0][0]} ({men[0][1]}) {men[0][2]}")
    if h["games"]:
        print(f"\nGames of the {h['mine']}")
        for g in h["games"]:
            print(f"  {g['name']:<24}{g['away']} {g['score'][1]}, {g['home']} {g['score'][0]}. {g['story']['headline']}.")


def show_weapons(args) -> None:
    league = open_league(args.file)
    hidden = secret(league) if league.mine else None
    holders = {p.weapon: [] for t in league.teams.values() for p in t.players if p.weapon}
    for t in league.teams.values():
        for p in t.players:
            if p.weapon:
                holders[p.weapon].append(f"{p.name} ({t.name})" + (f", earned {league.earned[p.id][0]}" if p.id in league.earned else ""))
    standings = race(league, hidden)
    for name, f in FEATS.items():
        print(f"{name} ({'/'.join(f.positions)}): {f.goal}")
        print(f"  Has it: {'; '.join(holders.get(name, [])) or 'nobody'}")
        for s in standings.get(name, [])[:3]:
            print(f"  After it: {s.player.name} ({s.team}) {f.text(s.value)}" + ("" if f.rate else f", on pace for {f.text(s.pace)}"))
    print("\nThe best player at each without a Weapon earns it when the season ends, if he reaches the mark.")


def play_next(args) -> None:
    league = open_league(args.file)
    mine = my_team(league)
    if league.season is None:
        league.start_season()
    season = league.season
    if season.over and not league.market:
        raise KeyError("The season is over. Start the next one with: python3 -m footballsim season --again")
    if last := secret(league):      # moving on, so there is nothing left to hide
        print(f"Last time: {tell(league, last)}\n")
    season.unseen = None
    todo = 99 if args.rest else max(1, args.weeks)
    while todo and league.market:
        todo -= 1
        n, before = league.market.round, len(league.news)
        yours = play_round(league)
        league.save(args.file)
        print(f"Free agency, round {n}: {sum(' sign ' in m[2] for m in league.news[before:])} players signed.")
        print("\n".join(f"  {line}" for line in yours + biggest(league, before)))
        if not league.market:
            print(f"\nFree agency is over, and the {league.year} season is next.")
            todo = 0 if gm_commands.what_is_wrong(league) else todo if args.rest else 0
    if league.market:
        print()
        write_league(league, PAGE)
        spring(league)
        return
    season = league.season
    if wrong := gm_commands.what_is_wrong(league):
        write_league(league, PAGE)
        if todo:
            raise KeyError(wrong)
        print(wrong)
        return
    if not todo:
        write_league(league, PAGE)
        print(coming_up(league))
        return
    while todo and not season.over:
        week, todo = season.week, todo - 1
        fixtures = season.fixtures(week)
        print(f"{week_name(week)}: playing {len(fixtures)} game{'s' if len(fixtures) > 1 else ''}...", flush=True)
        played = play_a_week(league, args.out, play=play_week)
        results, ours = played.results, played.ours
        hide = ours and not args.spoil and (todo == 0 or season.over)
        season.unseen = week if hide else None
        league.save(args.file)      # after every week, so stopping halfway loses nothing
        for r in results:
            if r is not ours:
                print("  " + tell(league, r))
        if ours and not hide:
            print("  " + tell(league, ours) + "   <- you")
        for what in played.news:
            if " trade " in what or " earns " in what or (" sign " in what and any(f"({n}" in what for n in (7, 8, 9))):
                print("  " + what)
    write_league(league, PAGE)
    print()
    if season.unseen:
        print(f"Your game is ready to watch: {args.out}. No spoilers until you play on.")
    elif season.over:
        print(f"The {league.teams[season.champion].full_name} are the {season.year} champions.")
        print(last_chance(league))
    if not season.over:
        # Who comes next in the playoffs would give away a hidden result.
        print("" if season.unseen and season.week > WEEKS else coming_up(league))
    show_inbox(league)
    print(f"Standings, scores and leaders are in {PAGE}")


def biggest(league: League, start: int, count: int = 6) -> list[str]:
    """The largest signings by other teams since then."""
    size = lambda text: float(text.rsplit("$", 1)[1].split("M")[0])
    new = [m[2] for m in league.news[start:] if " sign " in m[2] and league.mine not in m[3]]
    trades = [m[2] for m in league.news[start:] if " trade " in m[2]]
    return sorted(new, key=size, reverse=True)[:count] + trades


def watch_again(league: League, args) -> None:
    r = past_game(league, args.week, args.out)
    print(f"Week {r.week}, {league.teams[r.away].full_name} at {league.teams[r.home].full_name}, is ready to watch: {args.out}")


def watch(args) -> None:
    league = open_league(args.file)
    mine = my_team(league)
    if args.week:
        return watch_again(league, args)
    seed = args.seed if args.seed is not None else random.randrange(1_000_000)
    if args.against:
        other = league.find(args.against)
    else:
        rivals = [t for t in league.teams.values() if league.places[t.name] == league.places[mine.name] and t is not mine]
        other = random.Random(seed).choice(rivals)
    if other is mine:
        raise KeyError("Your team cannot play itself.")
    home, away = (other, mine) if args.away else (mine, other)
    game = GameSimulator(home, away, seed).play_game()
    write_game(game, args.out)
    print(f"{away.full_name} at {home.full_name} is ready to watch: {args.out}")
    if args.spoil:
        names = tuple(t.name for t in game.teams)
        print("\n" + "\n".join(describe(p, names, game.who(p)) for p in game.plays) + "\n\n" + box_score(game))
    print(f"To see this same game again: --seed {seed}")
