# Audit of the current user interface

Method: I read the code and played two scratch copies in a browser at 1440x900 (23 December 2026). Copy A was the week 3 league; copy B was a finished season taken into spring free agency. "Seen" means I saw it on screen. File references are relative to `/Users/johnk/PycharmProjects/american_footballsim/` and give line numbers. Three views were not reached naturally and were forced in the page: "you are the champions" and "choose your first team" by changing page data only, and the game's last play by jumping to it. No code was changed.

## 1. What is each screen like, and what feels like a generic web dashboard?

### Takeaway
The interface is clean, honest and readable, but every event has the same visual weight: white cards, thin grey borders, 15px system text and tables. Nothing says who you are, what is at stake or what happened before. This is more than nostalgia: big moments are shown the way settings changes are.

### Cited Findings

**Overall look**
- One system font, 15px base, off-white page, white bordered panels with 8 to 10px corners — [page.html:6-8, 20](footballsim/league/page.html), [app.css:27](footballsim/app/app.css)
- Font sizes in the two style sheets run from 12 to 32px. The 32px is a player's overall rating; the largest page title is 28px — [page.html:17](footballsim/league/page.html), [app.css:71](footballsim/app/app.css)
- A search of the four screen files found no transitions, animations, images, SVG, custom fonts, gradients or sound — [app.css](footballsim/app/app.css), [app.js](footballsim/app/app.js), [page.html](footballsim/league/page.html), [game_viewer.html](footballsim/game_viewer.html)
- A team's identity is a name, a city and two colors. There is no crest, stadium, founding year, history or rival — [names.py, TEAMS](footballsim/league/names.py). The second color is used only when a visitor's color clashes in the viewer — [game_viewer.py, team_colors](footballsim/game_viewer.py)
- The team color is a flat band. League screens and Free agents then add a fixed green header beneath it, so Milwaukee shows gold above green (seen) — [page.html:73](footballsim/league/page.html)
- Two different tests choose text color. On Milwaukee's gold the top bar is dark text (contrast about 5.5) and the header right below is white (about 3.2) (seen; ratios calculated) — [app.js:5-8](footballsim/app/app.js), [page.html:47, 73](footballsim/league/page.html)

**All teams / choosing a team**
- First impression: a product catalogue. 32 equal cards with three numbers, best players, Weapons and "Run this team" (seen) — [app.js:108-128](footballsim/app/app.js)
- Copy: "Which team do you want to run?" and "A good team wins sooner; a weak one is yours to build." The second line is good, and is the only hint of a fantasy — [app.js:110-111](footballsim/app/app.js)
- The first choice has no confirmation or ceremony. One click opens Home with a small notice: "You now run the Buffalo Blizzard." (seen) — [app.js:102](footballsim/app/app.js), [game.py:130](footballsim/app/game.py)
- The cards leave out the coach, the GM you replace and the owner. The first two exist in the data — [page.py, pack_league](footballsim/league/page.py)

**Home**
- First impression: a sports-site widget page. The match panel is right to come first, but its title is 15px grey and team names are 24px. No records at stake, form, last meeting, key matchup or sense of place (seen) — [app.css:28-32](footballsim/app/app.css), [app.js:135-164](footballsim/app/app.js)
- Trades, news, schedule, standings, player lines and Weapon races then compete as equal cards — [app.js:201-217](footballsim/app/app.js)
- "Around the league" contains only Weapon awards and trades. No scores, upsets or big performances — [game.py:255](footballsim/app/game.py)
- Playing a week is a dialog with a progress bar: "13 of 16 games finished" (seen) — [app.js:54-59](footballsim/app/app.js)

**Roster**
- First impression: a spreadsheet. Role, name, number, age, rating, cap, contract end, and a grey run-on list such as "arm 72, accuracy 71" with the season line beneath (seen) — [page.html:223-251](footballsim/league/page.html)
- Density is useful, but the star and the last backup have nearly the same row. A rating of 85 or more is only bold — [page.html:248](footballsim/league/page.html)
- The coach gets one sentence: "balanced play caller, blitzes now and then, bold on fourth down" — [page.html:227](footballsim/league/page.html)

**Player window**
- The best designed screen. A clear team header, large rating, bars against the average starter, contract and Weapon progress (seen) — [app.js:221-246](footballsim/app/app.js)
- But it describes an asset, not a person. No height, tendencies, personality, wishes, past seasons, former teams or signing story. His wish appears only inside the Extend dialog — [app.js:278](footballsim/app/app.js)
- Extend, Shop, Restructure and Cut sit above the skills. Cut looks like Shop — [app.js:254-261](footballsim/app/app.js)

**Front office**
- First impression: an accounting report. Four figures, then expiring deals, highest paid, and sentences about saving money (seen) — [page.html:193-208](footballsim/league/page.html)
- It lists trade offers but says "Answer them on the Home screen" (seen) — [page.html:192, 201](footballsim/league/page.html)
- No mandate, owner, plan, job security or record of your decisions.

**Free agents**
- First impression: a database query. A column headed "He" with "wants to start" (seen) — [page.html:210-217](footballsim/league/page.html)
- You cannot sign anybody in the browser. The page ends with `python3 -m footballsim offer "NAME"`, and a free agent's window has no actions (seen) — [page.html:216](footballsim/league/page.html), [app.js:232](footballsim/app/app.js), confirmed in [README.md](README.md)

**League tabs**
- Standings, Scores, Leaders and Moves are correct, compact tables. The Standings subtitle explains tie-breakers instead of the race — [page.html:126](footballsim/league/page.html)
- Player names in Leaders are plain text, not links — [page.html:152](footballsim/league/page.html). So are names in Weapons, Moves and news — [page.html:182-186, 220](footballsim/league/page.html), [app.js:169](footballsim/app/app.js)
- Other teams' games show only a score. No box score and nothing to watch — [page.html:135-140](footballsim/league/page.html)
- Playoffs are stacked tables, not a bracket. The championship is the last small table — [page.html:155-162](footballsim/league/page.html)
- Weapons, the most distinctive idea, is a four-column table with 13px names (seen) — [page.html:171-189, 25](footballsim/league/page.html)

**Watching a game**
- The strongest screen, and the only one with tension: dark scoreboard, broadcast-like field, down and distance, gold rings and name flashes for Weapons, and a play list that reveals itself (seen) — [game_viewer.html:128-147, 321-385](footballsim/game_viewer.html)
- It opens cold on the kickoff with the caption "Ready". No introduction, records, stakes or venue (seen) — [game_viewer.html:184-188, 432](footballsim/game_viewer.html)
- Captions are neutral and unpunctuated: a touchdown is "Touchdown", a made kick is "Good" — [game_viewer.html:149-183](footballsim/game_viewer.html)
- Every result stays up 1.8 seconds, from a kneel to a winning touchdown — [game_viewer.html:95, 396](footballsim/game_viewer.html)
- There is no ending. In a 37-34 loss the last state was the caption "Kneel", a clock of 0:29 and a "Restart" button (seen; reached by jumping to the last play) — [game_viewer.html:146, 393-400](footballsim/game_viewer.html)
- Your team can change color: Milwaukee was gold in the app and blue in its away game (seen) — [game_viewer.py, team_colors](footballsim/game_viewer.py)

**End of season**
- Same panel as any week: "The 2026 season is over", a bold 15px line naming the champion, three Weapon lines, then a contract count (seen) — [app.js:152-158](footballsim/app/app.js)
- It does not mention your own 5-12 finish in the summary. No review, awards, final score, farewell or look back (seen)
- Closing the year asks "Close the year?" and lists expiring players: 8 names "and 20 more" (seen) — [app.js:156-158](footballsim/app/app.js)

**Spring free agency**
- "661 players are looking for a team. You have 25 players and $207.8M of cap space." Then a list of thin positions (seen) — [home.py:22-27](footballsim/app/home.py)
- In round 1 the previous starting quarterback, Franklin Blaylock, left for Miami for $128.0M. The line read "The Tides sign QB Franklin Blaylock (77) for 4 years", with no sign that he had been yours (seen), although `old_teams` knows — [office.py:133](footballsim/league/office.py), [league.py, old_teams](footballsim/league/league.py)
- The heading "This season" still showed 2026 statistics in spring 2027 (seen) — [page.html:119](footballsim/league/page.html)

### Inferences
- The main visual fault is a missing scale of importance, not density. Football Manager-style weight can keep dense tables, but needs a few moments that break the grid.
- The copy is a real asset for clarity. Its fault is a single voice: the same calm system narrator tells you about cap room, a title and a lost quarterback.
- Terminal commands inside the game break the fiction more than any color or font does.
- The app shows the state of the league, but almost never what changed or why it matters.

### Gaps
- I did not test phone sizes, a real playoff run by the owner's team, or a full game watched at normal speed.
- I did not view the owner's live league, so his own experience may include states not covered here.
- Whether nostalgia also plays a part cannot be settled from code. The findings show only that there are concrete causes besides it.

## 2. Which big moments pass with only a small notice?

### Takeaway
Almost all of them. A dark notice at the bottom, five seconds long, is the shared treatment for taking a team, trading and cutting. A watched win or loss gets no result screen at all.

### Cited Findings

| Moment | What happens now | Source |
|---|---|---|
| First taking a team | Notice: "You now run the Buffalo Blizzard." (seen) | [game.py:130](footballsim/app/game.py) |
| Win or loss | After "Done watching: show the result", Home jumps to the next week. The result is only a row in the schedule, plus a changed record (seen after a 37-34 loss) | [app.js:291](footballsim/app/app.js), [game.py:133-138](footballsim/app/game.py) |
| "Just tell me the result" | Same call as above, so it also goes to Home without announcing the result (code) | [app.js:146](footballsim/app/app.js) |
| Trade | Notice: "The trade is done. Rhett Gaines joined you." No farewell to the man who left (seen) | [game.py:159, 196](footballsim/app/game.py) |
| Cutting a player | Small dialog about cap savings, then: "Theo Castellano is released. The Northmen sign him right away." (seen) | [app.js:258](footballsim/app/app.js), [game.py:172](footballsim/app/game.py) |
| Extension | Notice with the terms (code) | [talks.py, submit](footballsim/league/talks.py), [app.js:250](footballsim/app/app.js) |
| Free agent joins you | A list item: "... signs with you for ..." (code) | [market.py:226](footballsim/league/market.py) |
| A player earns a Weapon | One plain line at season's end; your own man looks like anyone else's (seen for others) | [app.js:154](footballsim/app/app.js) |
| Championship | "You are the champions!" in bold body text (seen, forced in the page) | [app.js:153](footballsim/app/app.js) |
| Closing the year | Progress dialog, then the free agency panel (seen) | [app.js:156-158](footballsim/app/app.js), [game.py:268](footballsim/app/game.py) |

- Notices last 5 seconds (9 for errors), and Home keeps no trace of them — [app.js:24-29](footballsim/app/app.js)
- The Castellano case shows the loss of meaning best. He was rated 85, had 8 rushing touchdowns in 3 games, had just run 71 yards for a touchdown, and went to a division rival. The game knew all of this. The dialog said "saves $1.4M this year" (seen)
- After he was cut, a trade offer for him stayed on Home; opening it said "That offer is off: somebody in it has moved." Trades clean the inbox, releases do not (seen) — [deals.py, finish_trade and release](footballsim/league/deals.py)
- Offers cannot be refused. The choices are look closer, accept, or let them expire — [app.js:171-188](footballsim/app/app.js)

### Inferences
- The missing result screen is the most damaging gap. The owner's rule is that results stay hidden until he asks, which builds suspense, and the app then never delivers the payoff.
- Consequence is lost at the moment of decision. Dialogs give the financial effect, never the football or human one.

### Gaps
- I did not complete an extension or a free agent signing on screen; those rows come from code.

## 3. What information already exists that could build story, history and consequence?

### Takeaway
A lot exists and is either hidden or flattened. But one thing is being thrown away: last season's results and statistics are replaced when the next season starts. History cannot be built until that is kept.

### Cited Findings

**Lost each year (most urgent)**
- The league holds one `season`. Starting the next one replaces it, with all results and player statistics — [league.py:76-84](footballsim/league/league.py)
- What survives: champions as (year, team), Weapons earned with their reason, and news text — [league.py:36-55](footballsim/league/league.py)
- `lineups`, needed to replay past games, is cleared at the start of the offseason — [market.py, begin_offseason](footballsim/league/market.py), [turns.py:77-88](footballsim/league/turns.py)
- "Past champions" is a two-column table without score, opponent or stars — [page.html:161](footballsim/league/page.html)

**Kept, but unused or barely used**

| Data | Where | Used now | Could become |
|---|---|---|---|
| Statistics per player per game, 38 kinds (such as contested catches, tackles broken with power, late touchdowns) | [season.py:27](footballsim/league/season.py), [deeds.py](footballsim/game/deeds.py) | Season totals, top tens, Weapon races | Player of the week, game logs, records, milestones |
| Every league result, with overtime flag and a seed that can replay it | [season.py:17-27](footballsim/league/season.py) | Scores table | Upsets, thrillers, rivalries, form |
| Coach: 3 skills, 4 personality traits, philosophy, favorite concepts | [coach.py:35-55](footballsim/game/coach.py) | One sentence | A coach page, his voice before and after games |
| GM: name, 3 skills, 4 personality traits | [gms.py:21-39](footballsim/league/gms.py) | Name and plan on rosters; trade dialogs say only "the Tides" | Named rivals with reputations, a caller for each offer |
| Reasons behind trade answers, and each team's strategy | [gms.py, judge and strategy](footballsim/league/gms.py) | Answers appear only when a trade is judged; plan is a header phrase | Dialogue |
| Player wishes: winning, loyalty, playing, tough agent | [talks.py:20-37](footballsim/league/talks.py) | One phrase, free agents and Extend only | A personality line on every player |
| Player tendencies (such as a quarterback's risk taking), height, arm length | [players.py](footballsim/engine/players.py) | Weight only | Scouting-style descriptions |
| News with year, week, teams | [office.py:73-76](footballsim/league/office.py) | Moves table | Timeline of your reign, player history |
| Former teams, releases, failed talks | [league.py:48-53](footballsim/league/league.py) | A column, and rules | "Faces his old team", grudges |
| Contracts, year by year, with money still owed for departed players | [money.py](footballsim/league/money.py) | Tables | "The deal that defined this team" |
| Play logs: call, coverage, pressures, broken tackles, turnovers, highlights | [simulator.py:27-39](footballsim/game/simulator.py), [game_viewer.py](footballsim/game_viewer.py) | Viewer only | Game story, turning point, key plays |
| Chance to win at any moment | [coach.py:108-119](footballsim/game/coach.py) | Coaches' decisions only | Turning point and tension, shown only after watching |

**Proof that stories are already there (scratch season 2026)**
- 147 of 285 games were decided by 8 points or fewer, and 18 went to overtime (counted from the saved file).
- Zeke Achebe ran for 345 yards in week 4 and later earned Freight Train. Jarrett Okafor threw for 513 yards in week 17. No screen shows single-game performances, though season leaders exist (counted from the saved file; checked in [page.html:149-154](footballsim/league/page.html)).
- The Empires reached the title by winning 14-13, 32-29 and 34-27. The end screen named only the champion (seen).

### Inferences
- A weekly front page, a result screen and player game logs need no new simulation, only selection and presentation of kept data.
- A small yearly summary would be enough to start history: standings, playoff scores, leaders, awards, season totals per player, and your record. Each season played before this exists is lost for good.
- News is stored as finished sentences, without player ids. Links and personal timelines need structured entries.
- Any headline, form guide or win-chance graph must leave out the hidden game. The existing known and full views in [season_page.py:45-98](footballsim/league/season_page.py) are the pattern to follow.

### Gaps
- Morale exists but was 50 for all players in the finished scratch season, so it carries no story yet — [players.py:104](footballsim/engine/players.py).
- Hidden `potential` must not be shown; the code says so — [league.py:34-35](footballsim/league/league.py).

## 4. Which unbuilt design features matter most to this feeling?

### Takeaway
In order: records and history (section 40), a real Inbox with the owner's expectations (17, 18), the press and fans (39), then your career and job security (34, 35). Screens themselves are listed as not designed.

### Cited Findings
- "User interface screens" and "Play-by-play commentary" are listed under "Not designed yet" — [football_sim_design.md, end](football_sim_design.md)
- **Section 40, legacy:** season summaries, record book, awards, career moments with highlights, retirement, Hall of Fame. Today: a list of champions and Weapons earned — [section 40](football_sim_design.md), [league.py:36-38](footballsim/league/league.py)
- **Section 17, Inbox and Calendar:** decisions that must be answered. Today `inbox` holds only trade offers — [section 17](football_sim_design.md), [league.py:52](footballsim/league/league.py)
- **Section 18, Owner:** goals, trust, patience, demands. README lists owners as missing — [section 18](football_sim_design.md), [README.md](README.md)
- **Section 39, press and fans:** stories with a public view and a true cause, at most one question a week, fan mood and favorites. No such code found — [section 39](football_sim_design.md)
- **Sections 34 and 35, career:** jobs, reputation, being fired. Today you can take any team at any time for free — [section 34](football_sim_design.md), [turns.py:25-35](footballsim/league/turns.py)
- **Section 21, bonds and promises:** morale and loyalty built over years — [section 21](football_sim_design.md)
- **Section 25, the week:** Monday to game day. Today it is one button — [section 25](football_sim_design.md), [app.js:161](footballsim/app/app.js)
- Also missing: the draft, aging, retirement and injuries — [README.md](README.md)

### Inferences
- Sacredness needs memory and the risk of loss. Section 40 supplies memory; sections 18, 34 and 35 supply risk. Styling alone cannot supply either.
- A light version of the Inbox and press can come first, using existing GMs, coaches, agents and facts, without the full morale system.
- Without aging and retirement, careers have no arc, so a Hall of Fame would be hollow for now. Records and season summaries would not.

### Gaps
- The order above is my judgment from this audit, not something the design document states.

## 5. What works well and must be kept?

### Takeaway
Keep the hidden results, the game viewer, the plain language, the honest explanation of costs, and the speed. The task is to add ceremony and memory around them.

### Cited Findings
- **Hidden results are thorough.** Standings, leaders, player lines, Weapon races and later playoff rounds all leave out the unseen game — [season_page.py](footballsim/league/season_page.py), [home.py:28-36](footballsim/app/home.py), [app.js:193](footballsim/app/app.js)
- **The viewer protects suspense.** Score, list and box score know only what you have watched — [game_viewer.html:128-129, 209-222](footballsim/game_viewer.html)
- **Every game is real and your games can be watched again** during the season — [README.md, difference 23](README.md), [turns.py:77-88](footballsim/league/turns.py)
- **Costs come before commitment**, in plain sentences — [office.py, CapAdvisor](footballsim/league/office.py), [app.js:262-279](footballsim/app/app.js)
- **Agent talks already have drama:** three tries, "is insulted", "is close", and walking away — [talks.py, submit](footballsim/league/talks.py)
- **Weapons are original,** with names, feats and yearly races — [earning.py](footballsim/league/earning.py)
- **Skill bars with an average mark** make ratings understandable — [app.js:233-239](footballsim/app/app.js)
- **Team color runs through the app**, and names are invented but believable — [app.js:34-35](footballsim/app/app.js), [names.py](footballsim/league/names.py)
- **Accessibility basics are present:** focus outlines, labels, keyboard control in the viewer — [page.html:10](footballsim/league/page.html), [game_viewer.html:425-431](footballsim/game_viewer.html)
- **Nothing to install:** plain HTML, CSS and JavaScript from a standard-library server — [server.py](footballsim/app/server.py)

### Inferences
Suggested order of work, by feeling gained for effort:
1. Save a summary of each season before it is replaced.
2. Build a full result screen after watching: score, turning point, best players, what it means for the standings.
3. Give rare moments their own full-screen treatment: taking a team, a title, a Weapon, the end of a year. Keep them rare.
4. Turn Home into a desk: one lead story, the next opponent with stakes, then messages from named people.
5. Put the person before the asset in the player window, and show football consequences when you cut or trade.
6. Remove terminal commands from the browser by allowing free agent offers and trade proposals there.
7. Then set a visual system: a display typeface from fonts already on the computer or bundled with the game, crests drawn in code, second colors, and one consistent rule for text on team colors.

### Gaps
- The effort order is a judgment from reading the code, not a measured estimate.
