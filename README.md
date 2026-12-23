# American football simulation

An engine built from [football_sim_design.md](football_sim_design.md), following its suggested build order.
Python 3.12, no dependencies. Tests need `pytest`.

## Run it

```bash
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
| 7. Management layer | Not started |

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

Missing everywhere so far: Weapons, injuries and hidden (scouted) ratings. In the one-on-one drill a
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
| `engine/memory.py` | 4 and 31, habits players learn |
| `passplay.py`, `runplay.py` | 10 and 32, run and summarize 11-on-11 plays |
| `engine/special_teams.py`, `engine/resolvers/kicking.py`, `engine/brains/special.py` | 12 and 16, kicks and returns |
| `game/state.py`, `game/rules.py`, `game/simulator.py`, `game/teams.py` | 1 and 11, downs, clock, penalties, the game |
| `game/coach.py` | 8 and 9, coaches calling plays |
| `game/matchups.py`, `game/matchups.json` | 8, the MatchupTable and how it is made |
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
