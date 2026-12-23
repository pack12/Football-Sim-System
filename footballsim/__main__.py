"""Command line: `python -m footballsim play`, `drill`, `rush`, `passes`, `runs`, `game`, `league`,
`roster`, `watch`, `season`, `next`, `report`, `history`, `saves`, `weapons`, `cap`, `free-agents`, `offer`, `cut`, `restructure`, `trade`, `shop`, `accept`, `fill`, `compare`, `matchups` or `replay`."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
from statistics import mean

from .drills import OneOnOne, PassRushDrill, RepResult, run_route, run_rush
from .engine.assignments import ROUTE_NAMES
from .engine.playbook import CONCEPTS, COVERAGES, RUNS
from .passplay import PassGame, run_mix
from .runplay import RunGame, run_run_mix
from .reports import PASS_HEADER, RUN_HEADER, RUSH_HEADER, blame_line, pass_row, read_line, run_row, rush_row


def table_row(name: str, reps: list[RepResult]) -> str:
    n = len(reps)
    thrown = [r for r in reps if r.throw_time is not None]
    if not thrown:
        return f"{name:<11} no passes thrown"
    share = lambda hits, base: 100 * sum(hits) / max(1, base)
    m = len(thrown)
    return (f"{name:<11}{share((r.outcome == 'catch' for r in thrown), m):6.1f}"
            f"{share((r.outcome == 'interception' for r in thrown), m):6.1f}"
            f"{share((r.detail == 'broken_up' for r in thrown), m):6.1f}"
            f"{share((r.detail == 'drop' for r in thrown), m):6.1f}"
            f"{share((r.detail in ('off_target', 'out_of_bounds') for r in thrown), m):6.1f}"
            f"{share((r.outcome == 'throw_away' for r in reps), n):7.1f}"
            f"{mean(r.separation_at_throw for r in thrown):8.2f}"
            f"{mean(r.separation_at_arrival for r in thrown):8.2f}"
            f"{share((r.contested for r in thrown), m):7.1f}"
            f"{mean(r.throw_time for r in thrown):7.2f}"
            f"{mean([r.yards for r in reps if r.outcome == 'catch'] or [0]):7.1f}"
            f"{share((r.fouls > 0 for r in reps), n):6.1f}")


HEADER = (f"{'route':<11}{'cmp%':>6}{'int%':>6}{'pbu%':>6}{'drop%':>6}{'miss%':>6}{'away%':>7}"
          f"{'sep@thr':>8}{'sep@arr':>8}{'cont%':>7}{'time':>7}{'air yd':>7}{'foul%':>6}")


RUSH_LOOKS = {
    "straight": {},
    "double RE": {"help_on": "RE"},
    "double DT": {"help_on": "DT"},
    "stunt tackle/end": {"stunt": "tackle_end"},
    "stunt end/tackle": {"stunt": "end_tackle"},
}


def main() -> None:
    from .league.saves import current_save
    parser = argparse.ArgumentParser(prog="footballsim")
    commands = parser.add_subparsers(dest="command", required=True)
    drill = commands.add_parser("drill", help="run many one-on-one reps and print a table")
    drill.add_argument("--reps", type=int, default=1000, help="reps per route")
    rush = commands.add_parser("rush", help="run five blockers against four rushers")
    rush.add_argument("--reps", type=int, default=1000, help="reps per look")
    passes = commands.add_parser("passes", help="run 11-on-11 pass plays at normal call rates")
    passes.add_argument("--reps", type=int, default=2000, help="plays in total")
    runs = commands.add_parser("runs", help="run 11-on-11 run plays at normal call rates")
    runs.add_argument("--reps", type=int, default=2000, help="plays in total")
    app = commands.add_parser("play", help="play in your browser")
    app.add_argument("--port", type=int, default=8137)
    app.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    league = commands.add_parser("league", help="your league: make one, pick a team, see everybody")
    league.add_argument("--new", action="store_true", help="start a new league; an old one is kept under another name")
    league.add_argument("--pick", metavar="TEAM", help="the team you run")
    roster = commands.add_parser("roster", help="print a team's roster; yours if you name none")
    roster.add_argument("team", nargs="?")
    watch = commands.add_parser("watch", help="your team plays a game, and you get a page to watch it on")
    watch.add_argument("--against", metavar="TEAM", help="default: a team from your division")
    watch.add_argument("--away", action="store_true", help="play at their place")
    watch.add_argument("--spoil", action="store_true", help="print the play-by-play and box score too")
    watch.add_argument("--out", type=Path, default=Path("replay_game.html"))
    watch.add_argument("--week", type=int, help="watch a game your team already played this season instead")
    season = commands.add_parser("season", help="your season so far; starts one if there is none")
    season.add_argument("--spoil", action="store_true", help="also tell the result of your last game")
    season.add_argument("--again", action="store_true", help="once a season is over, start the next one")
    after = commands.add_parser("next", help="play the next week")
    after.add_argument("--weeks", type=int, default=1, help="play this many; only the last game of yours stays a secret")
    after.add_argument("--rest", action="store_true", help="play until there is a champion")
    after.add_argument("--spoil", action="store_true", help="tell your result right away")
    after.add_argument("--out", type=Path, default=Path("replay_game.html"))
    tell = commands.add_parser("report", help="the story of one of your games")
    tell.add_argument("--week", type=int, help="default: your last game")
    tell.add_argument("--spoil", action="store_true", help="also for a game you have not watched")
    past = commands.add_parser("history", help="every finished season")
    past.add_argument("year", type=int, nargs="?")
    saves = commands.add_parser("saves", help="your saved leagues, and which one you are playing")
    saves.add_argument("--load", metavar="NAME", help="play this one from now on")
    saves.add_argument("--copy", metavar="NAME", help="make a copy, such as before you try something")
    weapons = commands.add_parser("weapons", help="who has a Weapon, how each is earned, and who is after it")
    cap = commands.add_parser("cap", help="who earns what, and how much room there is; yours if you name no team")
    cap.add_argument("team", nargs="?")
    market = commands.add_parser("free-agents", help="players without a team, and what they ask")
    market.add_argument("position", nargs="?", help="such as QB, WR, OL, EDGE, LB or CB")
    offer = commands.add_parser("offer", help="offer a contract to a free agent, or a longer one to a player of yours")
    offer.add_argument("player")
    offer.add_argument("--years", type=int, default=1)
    offer.add_argument("--pay", type=float, metavar="MILLIONS", help="a year; leave it out to hear what he asks")
    offer.add_argument("--guaranteed", type=float, metavar="PERCENT", help="default: what is usual for him")
    cut = commands.add_parser("cut", help="release a player; tells you what it costs first")
    cut.add_argument("player")
    move = commands.add_parser("restructure", help="turn salary into a bonus: room now, paid for later")
    move.add_argument("player")
    move.add_argument("--amount", type=float, metavar="MILLIONS", help="default: as much as possible")
    trade = commands.add_parser("trade", help="propose a trade and hear the answer")
    trade.add_argument("--send", nargs="+", metavar="PLAYER")
    trade.add_argument("--get", nargs="+", metavar="PLAYER")
    shop = commands.add_parser("shop", help="ask every team what it would give for a player of yours")
    shop.add_argument("player", nargs="+")
    accept = commands.add_parser("accept", help="look at a trade you were offered, and take it")
    accept.add_argument("number", type=int, nargs="?")
    fill = commands.add_parser("fill", help="sign inexpensive free agents until you have 53 players")
    for p in (cut, move, trade, accept):
        p.add_argument("--yes", action="store_true", help="do it, not only show it")
    gm = (cap, market, offer, cut, move, trade, shop, accept, fill)
    for p in (app, league, roster, watch, season, after, weapons, tell, past, saves, *gm):
        p.add_argument("--file", type=Path, default=current_save(), help="another league than the one you are playing")
    for p in (league, watch):
        p.add_argument("--seed", type=int, help="default: a random one")
    game = commands.add_parser("game", help="play a full game and print the box score")
    game.add_argument("--home", default="Home")
    game.add_argument("--away", default="Away")
    game.add_argument("--edge", type=float, default=0.0, help="how much better the home team is, in rating points")
    game.add_argument("--plays", action="store_true", help="print the play-by-play too")
    game.add_argument("--out", type=Path, help="also write the game to an HTML page you can watch")
    game.add_argument("--home-color", help="such as #b3261e; default: picked from the name")
    game.add_argument("--away-color")
    against = commands.add_parser("compare", help="compare simulated games with real NFL seasons")
    against.add_argument("--games", type=int, default=60)
    against.add_argument("--seasons", type=int, nargs="+", default=[2023, 2024, 2025])
    against.add_argument("--off", action="store_true", help="only what is off by more than chance")
    commands.add_parser("matchups", help="rebuild the coaches' matchup table, after changing the engine")
    replay = commands.add_parser("replay", help="write reps to an HTML page you can watch")
    replay.add_argument("--out", type=Path, default=Path("replay.html"))
    replay.add_argument("--route", choices=ROUTE_NAMES, help="default: one rep of every route")
    replay.add_argument("--reps", type=int, default=1)
    replay.add_argument("--rush", action="store_true", help="show the pass rush drill instead")
    replay.add_argument("--passes", action="store_true", help="show 11-on-11 pass plays instead")
    replay.add_argument("--runs", action="store_true", help="show run plays instead")
    replay.add_argument("--run", choices=RUNS, help="with --runs; default: all of them")
    replay.add_argument("--concept", choices=CONCEPTS, help="with --passes; default: all of them")
    replay.add_argument("--coverage", choices=COVERAGES, help="with --passes or --runs; default: they rotate")
    for p in (drill, rush, passes, runs, game, against, replay):
        p.add_argument("--seed", type=int, default=1)
    for p in (drill, replay):
        p.add_argument("--press", action="store_true", help="corner lines up in press")
    args = parser.parse_args()

    if args.command == "play":
        from .app.server import play
        raise SystemExit(play(args.file, args.port, not args.no_browser))
    if args.command == "drill":
        everything = []
        print(HEADER)
        work = partial(run_route, seed=args.seed, reps=args.reps, press=args.press)
        with ProcessPoolExecutor() as pool:     # routes are independent sessions
            for name, reps in zip(ROUTE_NAMES, pool.map(work, ROUTE_NAMES)):
                everything += reps
                print(table_row(name, reps))
        print(table_row("all", everything))
    elif args.command == "rush":
        print(RUSH_HEADER)
        work = partial(run_rush, seed=args.seed, reps=args.reps)
        with ProcessPoolExecutor() as pool:
            for name, reps in zip(RUSH_LOOKS, pool.map(work, RUSH_LOOKS.values())):
                print(rush_row(name, reps))
                if name == "straight":
                    print("  " + blame_line(reps))
    elif args.command == "passes":
        games = 10
        with ProcessPoolExecutor() as pool:
            plays = [p for game in pool.map(partial(run_mix, reps=max(1, args.reps // games)),
                                            range(args.seed, args.seed + games)) for p in game]
        print(PASS_HEADER)
        for name in CONCEPTS:
            print(pass_row(name, [p for p in plays if p.concept == name]))
        print()
        for name in COVERAGES:
            print(pass_row(name, [p for p in plays if p.coverage == name]))
        print("\n" + pass_row("all", plays) + "\n" + read_line(plays))
    elif args.command == "runs":
        games = 10
        with ProcessPoolExecutor() as pool:
            plays = [r for game in pool.map(partial(run_run_mix, reps=max(1, args.reps // games)),
                                            range(args.seed, args.seed + games)) for r in game]
        print(RUN_HEADER)
        for name in RUNS:
            print(run_row(name, [r for r in plays if r.run == name]))
        print()
        for name in COVERAGES:
            print(run_row(name, [r for r in plays if r.coverage == name]))
        print("\n" + run_row("all", plays))
    elif args.command == "compare":
        from .calibration.metrics import compare, measure
        from .calibration.real import read_season
        from .calibration.simulated import play_games
        with ProcessPoolExecutor(3) as pool:
            real = [g for season in pool.map(read_season, args.seasons) for g in season]
        print(f"{len(real)} real games, {args.games} simulated. +/- is the sim's margin of error;"
              " * means chance does not explain the gap.")
        print(compare(measure(real), measure(play_games(args.games, args.seed)), args.off))
    elif hasattr(args, "file"):
        from .league.commands import run
        raise SystemExit(run(args))
    elif args.command == "matchups":
        from .game.matchups import build
        from .game.coach import TABLE
        build(TABLE)
        print(f"Wrote {TABLE}")
    elif args.command == "game":
        from .game.box_score import box_score, describe
        from .game.simulator import GameSimulator
        from .game.teams import make_team
        from .game_viewer import write_game
        teams = make_team(args.home, args.seed, args.edge), make_team(args.away, args.seed)
        played = GameSimulator(*teams, args.seed, keep_frames=args.out is not None).play_game()
        names = args.home, args.away
        if args.plays:
            print("\n".join(describe(p, names) for p in played.plays) + "\n")
        print(box_score(played))
        if args.out:
            write_game(played, args.out, args.home_color, args.away_color)
            print(f"\nWrote {args.out}")
    else:
        from .viewer import write_replay
        if args.rush:
            drill = PassRushDrill(args.seed)
            plays = [(f"{name}: {r.outcome}", r.log) for name, look in RUSH_LOOKS.items()
                     for r in (drill.run(**look) for _ in range(args.reps))]
        elif args.passes:
            game, looks = PassGame(args.seed), list(COVERAGES)
            plays = []
            for i, concept in enumerate([args.concept] if args.concept else CONCEPTS):
                for j in range(args.reps):
                    p = game.run(concept, args.coverage or looks[(i + j) % len(looks)], args.press)
                    plays.append((f"{concept} against {p.coverage}: {p.outcome}, {p.yards:.0f} yd"
                                  .replace("_", " "), p.log))
        elif args.runs:
            game, looks = RunGame(args.seed), list(COVERAGES)
            plays = []
            for i, name in enumerate([args.run] if args.run else RUNS):
                for j in range(args.reps):
                    for side, way in ((1.0, "left"), (-1.0, "right")):
                        call = args.coverage or looks[(2 * i + j + (side < 0)) % len(looks)]
                        r = game.run_ball(name, call, side)
                        plays.append((f"{name} {way} against {r.coverage}: {r.yards:.0f} yd"
                                      .replace("_", " "), r.log))
        else:
            session = OneOnOne(args.seed)
            names = [args.route] if args.route else ROUTE_NAMES
            reps = [session.run(n, args.press) for n in names for _ in range(args.reps)]
            plays = [(f"{r.route}: {r.detail or r.outcome}".replace("_", " "), r.log) for r in reps]
        write_replay(plays, args.out)
        print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
