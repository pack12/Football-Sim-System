# American football simulation

An engine built from [football_sim_design.md](football_sim_design.md), following its suggested build order.
Python 3.12, no dependencies. Tests need `pytest`.

## Run it

```bash
python3 -m footballsim league --new
python3 -m footballsim league --pick "Boston"
python3 -m footballsim next
python3 -m footballsim watch
python3 -m footballsim drill --reps 1000 --press
python3 -m footballsim rush --reps 1000
python3 -m footballsim passes --reps 2000
python3 -m footballsim runs --reps 2000
python3 -m footballsim game --plays --out replay_game.html
python3 -m footballsim compare --games 60 --off
python3 -m footballsim replay --out replay.html
python3 -m footballsim replay --rush --out replay_rush.html
python3 -m footballsim replay --passes --concept mesh --coverage cover_3 --reps 5 --out mesh.html
python3 -m footballsim replay --runs --out replay_runs.html
python3 -m pytest
```

**The easiest way to play is in your browser:** `python3 -m footballsim play`. Choose a team, watch your game, answer trade offers and go through the offseason with buttons. It runs only on your computer, needs nothing
installed, and saves to the same league as the commands below. Click any
player for all his skills next to the average starter, his contract and his Weapon progress. Your own can be extended,
shopped, restructured or cut there, and the cost is always shown first. Signing free agents and proposing trades
yourself still take the commands; reload the page afterwards. Press Ctrl+C in the terminal to stop.

`league --new` makes 32 teams of 53 named players and writes `league.html`, where you can look through
them. `league --pick` chooses the one you run. `roster` prints it, or any other team's. `watch` plays your
team against a division rival, or `--against` anyone, and writes `replay_game.html`; add `--spoil` to print
the result too. The league is kept in `saves/league.json`. Starting a new one renames the old one.

`next` plays the next week of your season: all 16 games for real, in about 15 seconds. Your own game goes to
`replay_game.html`, and its result stays a secret, there and in `league.html`, until you ask or play on.
`next --weeks 4` plays several, `next --rest` plays until there is a champion (about five minutes), and
`--spoil` tells you right away. `season` shows where you stand. `watch --week 3` brings back any game you
have played. After the championship, `season --again` starts the next year. The league is saved after every
week, so you can stop whenever you like.

You are also the general manager. Nothing that cannot be taken back happens without `--yes`; without it you only
hear what it would do. Player names can be shortened as long as they are clear.

| Command | What it does |
|---|---|
| `cap`, `cap "Dallas"` | Who earns what, how much room there is, and the best ways to make more |
| `free-agents WR` | Players without a team, what they ask and what they care about |
| `offer "NAME"` | Hear what he asks. Add `--years 3 --pay 8.5` to offer it; `--guaranteed 60` buys a lower price |
| `cut "NAME"`, `restructure "NAME"` | Make cap room, now or at the cost of later years |
| `shop "NAME"` | What other teams would give for him |
| `trade --send "A" "B" --get "C"` | Propose a trade and hear the answer |
| `accept 1` | Take a trade that was offered to you after a week |
| `fill` | Sign inexpensive players until you have 53 |

Your own players talk about a longer deal in their last two years. After the championship, `season --again` opens
free agency: four rounds in which every team bids before any player decides. Make your offers, then `next`.

`drill` prints one-on-one results per route; leaving out `--press` puts the corner in off coverage.
`rush` prints five blockers against four rushers: straight, with a double team, and with stunts.
`passes` prints 11-on-11 pass plays, with concepts and coverages called about as often as a normal
team calls them. `runs` does the same for run plays: `before` and `after` are yards before and after
the first defender gets to the runner. `replay` writes a page you can watch. All take `--seed`.

`game` plays a full game between two made-up teams and prints the box score. `--plays` adds the
play-by-play, `--out` writes the game to a page you can watch, `--edge 5` makes the home team clearly
better, and `--home` and `--away` name them. A game takes about 5 seconds.

The game page plays every down in order, with a scoreboard, a play list and a box score that only know
what you have watched so far. Space plays and pauses, and the left and right arrows change plays. Colors
come from the team names, or from `--home-color "#b3261e"` and `--away-color`. It is one file with nothing
to install, so you can send it to someone.

`compare` plays games and scores them against real seasons with the same code, with margins of error.
`--off` shows only what chance does not explain. It needs the data files described below.

After changing how plays work, run `python3 -m footballsim matchups`. It plays every call against every
coverage and rewrites the table the coaches decide from. It takes a few minutes.

In the `rush` table, `win%` is how often a rusher gets free within 2.5 s, `hold%` is how often
nobody does, `pr` and `sk` are pressures and sacks by that many seconds, and `clean%` is how often
the line passes off a stunt.

## Real data

`compare` reads NFL play-by-play from [nflverse](https://github.com/nflverse/nflverse-data), used under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Put `play_by_play_2023.csv.gz`, `..._2024` and
`..._2025` from its [pbp release](https://github.com/nflverse/nflverse-data/releases/tag/pbp) in `data/`.
Nothing else needs them. Tune on 2023 and 2024 only, and keep 2025 to check the result. Kickoffs are the
exception, because their rules changed.

## Progress

| Step | Status |
|---|---|
| 1. One receiver against one cornerback | Working, tuned in step 6 |
| 2. Pass rush: five blockers against four rushers | Working, tuned in step 6 |
| 3. Full pass play, 11 on 11 | Working, tuned in step 6 |
| 4. Run play | Working, tuned in step 6 |
| 5. Full game | Working, tuned in step 6 |
| 6. Mass testing against real play-by-play | Working: tuned on 2023 and 2024, checked on 2025 |
| 7. Management layer | Started: the league, seasons, contracts, the cap, trades and free agency |

Weapons: all 22 are in, and coaches plan around them. Three answers in the design need things that are not built:
motion before the snap (Phantom), audibles (Puppet Master) and quarterbacks rolling out (No Fly Zone). Until
then those three are harder to beat than they should be. They were not balanced against real NFL numbers, on
purpose. Teams made by `game` have none, so `compare` still measures the engine on its own.

**Saves**, at the top right, starts a new save next to the ones you have, and loads, copies, renames or deletes them.
Each is a file in `saves/`; a deleted one is only moved to `saves/deleted/`. Typed commands always work on the one that
is loaded. `saves` lists them, and `saves --load "NAME"` switches.

A new save first asks how you want to watch: commentary, the full game or key highlights, the speed, and what the player
circles say. Every game of that save starts that way. **Viewing settings** under Saves changes it later, and the
dropdowns below a game change it for that game only.

**Continue** opens your game right away: it is played first, and usually before you ask, while you are on Home. The
other games of the week are played behind it. **Skip to the result** plays the week without watching.

The game viewer has a commentator, in the bar at the bottom. He only knows what has happened so far, so he never gives
anything away. For games of your league he also knows the season up to that week: records, streaks, earlier meetings, who is
in form, what is at stake, and who is after a Weapon. The teams wait a moment before some snaps while he talks, which adds about three to four minutes to a
game at normal speed. Choose No Commentary for the short captions and the old pace.

Every season is written down for good when its offseason starts: standings, every score, leaders, all player totals,
your season in review, and a book of each of your games with its scoring, best players and the play that mattered most.
Open it under League, History, or with `history` and `history 2026`. `report` tells the story of your last game; for
one you have not watched it needs `--spoil`. In the browser a watched game ends with its result on the whole screen,
and so do taking over a team, a title, a Weapon one of yours earned, and the season. A click or a key skips ahead.

Weapons can also be earned. Each has one feat, such as breaking 102 tackles with power for Freight Train. When a
season ends, the best player at each feat who has no Weapon yet gets it, if he reached the mark. That is about three
players a year. `weapons` lists the feats and who is after them, and so do Home and All Weapons in the browser.
Nothing is evened out between teams, and nobody loses a Weapon yet.

Within step 7, there is no draft, and so no draft picks to trade. Injuries, aging, morale, waivers, practice squads,
franchise tags, contract incentives, holdouts, owners and coaching staffs are missing too. Because nobody ages, retires
or enters the league yet, the bargain rookie deals run out after a few years and are not replaced.
Ratings are shown exactly, because scouting reports are not built. Every team carries the same number of
players at each position, and the best man always starts.

Within step 6, what is still off by more than chance against 2025: too few throws of 20 yards or more
and too few big pass plays, medium throws caught too often, too many sacks, too few scrambles, and runs that gain 4 to 19
yards too rarely and 20 or more too often. Play-by-play has no player tracking, so things like how open
receivers are remain tuned by feel. `rush`, `passes`, `runs` and `drill` use the same tuned engine.

Within step 5: every snap is from the middle of the field, with no hash marks. The same 22 starters play
every down, so there are no substitutions or personnel groups. Fake kicks, spikes, audibles and motion are
missing, as are pass interference by the offense, intentional grounding and most rarer fouls. Teams are
random, not real ones.

Within step 4, there are no draws, options or quarterback runs by design.

Within step 3, coverage disguises are missing. The offense always lines up the same way (three
receivers, a tight end and a back). The `passes` and `runs` drills always start on its own 30.

In the step 2 drill the quarterback only holds the ball and slides in the pocket.

Missing everywhere so far: injuries and hidden (scouted) ratings. In the one-on-one drill a
catch ends the play.

## Where things are

| File | Design section |
|---|---|
| `engine/simulator.py` | 2, the 0.1 s loop |
| `engine/state.py` | 2, the truth |
| `engine/view.py` | 3, what each player believes |
| `engine/brains/` | 4, 13 and 15, decisions, one file per kind of player |
| `engine/actions.py` | 4, what a brain can ask for |
| `engine/playbook.py` | 8, pass concepts, coverages and how they line up |
| `engine/resolvers/run_blocking.py` | 32, run blocks and blocks after the catch |
| `engine/resolvers/tackling.py` | 30, tackles, broken tackles, strips and sacks |
| `engine/resolvers/loose_ball.py` | 12, fumbles |
| `engine/assignments.py`, `engine/schedule.py` | 5, routes and their timing |
| `engine/resolvers/passing.py` | 12 and 29, ball flight and catching |
| `engine/resolvers/press.py` | 33, press coverage |
| `engine/resolvers/blocking.py` | 28 and 31, blocks, stunts, pressure and sacks |
| `engine/weapons.py`, `engine/weapons.json` | 7, Weapons: the catalog, and the one place that applies them |
| `league/arming.py` | 7, who starts with one |
| `game/commentary.py`, `league/briefing.py` | The commentator and what he knows about the season, working from the play logs with his own random generator |
| `league/history.py`, `game/book.py` | 40, the record of each season and game, and the words for them |
| `league/earning.py`, `game/deeds.py` | 7, how one is earned, and the statistics that decide it |
| `engine/memory.py` | 4 and 31, habits players learn |
| `passplay.py`, `runplay.py` | 10 and 32, run and summarize 11-on-11 plays |
| `engine/special_teams.py`, `engine/resolvers/kicking.py`, `engine/brains/special.py` | 12 and 16, kicks and returns |
| `game/state.py`, `game/rules.py`, `game/simulator.py`, `game/teams.py` | 1 and 11, downs, clock, penalties, the game |
| `game/coach.py` | 8 and 9, coaches calling plays |
| `game/matchups.py`, `game/matchups.json` | 8, the MatchupTable and how it is made |
| `league/league.py`, `league/talent.py`, `league/names.py` | 17 and 36, teams, 53-man rosters, depth charts, saving |
| `league/schedule.py`, `league/season.py`, `league/matches.py`, `league/season_page.py` | 17, 24 and 25, the schedule, standings, playoffs, and playing a week |
| `league/money.py`, `league/office.py` | 17 and 22, contracts, the cap, prices, and every roster move |
| `league/gms.py`, `league/talks.py`, `league/market.py` | 18, 22 and 26, computer GMs and trades, agents, free agency |
| `app/server.py`, `app/game.py`, `app/home.py` | The game in the browser: a small local server, one long job at a time, the Home screen |
| `league/saves.py` | Several leagues side by side, and which one is being played |
| `league/viewing.py` | How each save likes its games shown |
| `app/ahead.py` | Plays your next game early, and again when a roster changes |
| `app/player.py`, `league/deals.py` | 22, one player's screen, and what you can do about him, shared with the commands |
| `app/app.js`, `app/app.css` | Its screens, on top of `league/page.html` |
| `league/turns.py` | What moves a league forward, shared by the commands and the browser |
| `league/gm_commands.py`, `league/gm_page.py` | What you can do as GM, and the pages for it |
| `league/page.py`, `league/page.html`, `league/commands.py` | The league page, and `league`, `roster` and `watch` |
| `calibration/` | Step 6: real and simulated games as the same records, and the metrics that score both |
| `game/box_score.py` | Play-by-play and statistics, from the logs only |
| `game_viewer.py`, `game_viewer.html` | 1, the Viewer: packs a game's logs into a page, and the page itself |
| `drills.py`, `viewer.py` | Practice setup and the simpler replay for drills, outside the engine |

## Where the code differs from the design

1. **Press contact has its own resolver.** Diagram 33 describes the contest, but none of the nine
   resolvers in diagram 2 owns it. `PressModel` does, with a `HandFight` in `PlayState`.
2. **`decide(view)` instead of `decide(agent, view)`.** Passing the real `PlayerAgent` would let a
   brain read or change the truth, which rule 1 forbids. What he knows about himself is `view.me`.
3. **`MoveAction` has a `face` direction.** Without it a backpedal and a sprint are the same thing.
4. **`ThrowAction.receiver` and similar fields are ids,** so an action never carries live state.
5. **Views lag through belief, not position.** Until a defender notices a break, he sees where the
   receiver is but still thinks he is headed the old way. That is the source of separation.
6. **`RouteSchedule` is new.** It is the route run with no contact. The quarterback throws to it,
   and `time_behind` is measured against it.
7. **A `BlockEngagement` has one rusher and up to two blockers.** The design allows several rushers,
   but one man blocking two never happens in this model.
8. **`PassSetAction` also carries the move he expects.** Diagram 31 asks "tackle expected it?", and
   only the blocker's own brain should answer that.
9. **The quarterback's eyes are simply where he faces.** There is no `LookOffAction`: zone defenders
   lean toward his facing, and a smart quarterback faces away from his first read.
10. **Late defenders rally deeper than the catch.** The design does not say what a defender does when
    he cannot reach the ball in time. Without this rule, short catches kept going for touchdowns.
11. **Run blocks have their own resolver.** `RunBlockModel` shares `BlockEngagement` with the pass rush
    but plays by different rules: the point is to move a man and seal him, not to protect a spot.
12. **Linemen give the play away.** Linebackers read run from linemen firing out, before the handoff.
    On play action only the inside three sell it, because the ends run past a tackle who does.
13. **The last man back lines up with the runner before closing.** The design does not say how a safety
    tackles in space. When he charged at full speed, one cut turned a short run into a touchdown.
14. **A gap is part of a defender's job, not his whole job.** Diagram 5 names `RunFit` without saying
    what is in it. Here it hangs on the coverage or rush assignment, since nobody knows yet whether the
    play is a run. `fit_gaps` shares the gaps out from where people line up, so a new call gets them
    for free. A linebacker reads the run from his gap, then flows a step behind the ball; standing in
    the gap until the runner arrived was tried and was much worse.
15. **A change of possession turns the field around.** The engine always has the offense going one way.
    When a kick is caught or a ball is taken away, positions are mirrored and the sides trade places, so
    running, blocking and tackling need no second version. `EventLog` keeps the first offense's direction.
16. **Kickoffs follow the 2025 NFL rules**, which diagram 1 leaves to `Ruleset`: a landing zone, nobody
    moving until the ball comes down, and a touchback at the 35.
17. **The coaches' `WinModel` is a formula, not learned.** Score, time and field position go into one
    curve. Diagram 8 does not say where it comes from. Real play-by-play in step 6 could replace it.
18. **Zone defenders break on the quarterback's eyes.** Diagram 15 has them drop and carry receivers.
    Without this they stood 5 to 7 yards from the average catch, and teams scored 45 points a game.
19. **Ratings are measured from an average starter.** The design has no overall rating. Here 75 is an average
    starter at any position and 90 is a star, so a guard and a quarterback can be compared. Teams differ by
    about as many points a game as NFL teams do once luck is taken out.
20. **Potential is kept by the league, not by the player.** Diagram 17 has it on `Player` as hidden. Apart,
    no brain, coach or page can show it by accident.
21. **A Weapon can change something about an opponent by way of its owner.** Diagram 7 gives each effect a target,
    self or opponent. Here every effect belongs to the man who has it, and the resolver decides whom it touches,
    such as the receiver an Eraser is running with.
22. **Puppet Master works through his coach.** He may change the coverage once before the snap, after learning the
    play. This is the one exception design rule 8 allows.
23. **There is no `QuickMatch`.** Diagram 17 has one for games nobody watches. A full week takes about 15 seconds
    on this engine, so every game is a `FullMatch`. All statistics come from plays that happened, and any game
    can be watched later, because its seed is kept.
24. **The offseason is only free agency.** Players change teams but not age or ratings. The rest of diagram 24 comes
    with the draft and player development.
25. **Contracts are kept by the league, not by the player.** Diagram 17 links them to `Player`. The match engine
    never needs them, so they sit next to potential in `League`.
26. **Trades run on value, with safeguards.** Each computer GM misjudges players a little, by his talent judgment.
    To keep that from being a money machine, whoever gives up the best player wants extra, spare parts count for less
    and less, and a team that trades all the time pays more each time. A player you release cannot come back to you
    that year, or every deal could be swapped for a cheaper one.
27. **Weapons are earned by feats.** Diagram 7 does not say where they come from. The marks were set from full
    simulated seasons, one-on-one blocks are the only ones that count for linemen, and a game played before somebody
    earned his Weapon is still shown the way it was.
28. **Prices follow the league's money.** `MarketModel` finds the price level each spring at which the players fit under
    all the caps. The cap stays at $300M, and at most $40M of unused room carries over.
