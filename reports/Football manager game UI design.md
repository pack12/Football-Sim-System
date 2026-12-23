# Your sim needs memory and ceremony

It isn't just nostalgia. Some of what you miss is years of personal history with Football Manager (FM), which no new game can hand you. But your game also has concrete gaps that would leave a newcomer cold: a championship is announced in ordinary 15-pixel bold text, a game you watched ends without a result screen, and each season's results and statistics are replaced when the next season starts. FM feels heavy because it remembers what happened, marks the big days, and shows what your decisions did. Good looks help, but they come after those three. The first job is to **save a permanent record of every season before the next one replaces it**, because everything else about history depends on that. The second is a proper result screen after each of your games. After that, I recommend an identity of its own, "the front office and the broadcast": weekday screens that look like club documents, game days that look like television. That would change the clean sports-app look you approved earlier, so it is your choice, and the first three phases work with either look. One caution: no study found in this research directly measures "weight" in a game interface, so the links from research to your game are reasoned inference, not proof.

## Nostalgia is real, but it doesn't explain the gap

**My judgment is that design explains more of the gap than nostalgia does.** I can't give you a percentage, because no source separates the two for Football Manager.

The case for nostalgia is fair. Writers looking back at Championship Manager 01/02 name nostalgia openly ([TechRadar](https://www.techradar.com/features/championship-manager-season-01-02)). Usability expert Jakob Nielsen argues that regular users often dislike a new design simply because it is new, though that is expert opinion and not a controlled study ([Nielsen Norman Group](https://www.nngroup.com/articles/fresh-vs-familiar-aggressive-redesign/)). FM's attachment is also self-made. One essay describes each save as a private alternate history in which players invent their own goals, down to wearing a suit for a cup final ([VICE](https://www.vice.com/en/article/football-manager-greg-johnson-322)). You have those years with FM and not yet with your own game.

The case for design comes from FM's own recent stumble:

- **FM26 (November 2025) was the troubled redesign.** It rebuilt every screen from tiles that opened into cards. Reviewers made checkable complaints: smaller text, extra clicks to read news, and staff ratings changed from numbers to words, which made comparison harder ([TheSixthAxis](https://www.thesixthaxis.com/2025/11/04/football-manager-26-review/)). One said it resembled a business dashboard ([WayTooManyGames](https://waytoomany.games/2025/11/10/review-football-manager-26)). The studio's own designer later said the tiles caused more usability problems than expected ([Inven Global](https://www.invenglobal.com/articles/23673/fm26-developer-why-we-had-to-change-the-ui)).
- **FM27 (November 2026) is the latest release.** It moved navigation back into fixed menus, used tiles mainly for information, and gave tables more room ([Sports Interactive](https://www.footballmanager.com/fm27/features/fm27-clearer-interface-smoother-navigation)). One mid-November snapshot showed 82% positive from 7,059 Steam reviews ([games.gg](https://games.gg/football-manager-27/review/)).

If players only wanted the past back, FM27 should not have recovered while keeping the new engine. That is suggestive, not proof, since bugs were fixed and features returned too. The most useful verdict for you is a reviewer who found FM27 much easier to use but "still missing the spark the series used to have" ([TheSixthAxis](https://www.thesixthaxis.com/?p=478364)). **Being easy to use and feeling important are separate jobs.** Your game does well on the first and has barely started the second.

A handy test for anything you miss from FM: would someone who had never played it benefit? Dated messages, player histories and end-of-season pauses pass. A particular skin or a 2001 squad list does not.

## Weight comes from consequence, memory and rare big moments

FM and its rivals create weight in four ways. The examples are documented; the claim that they produce the feeling is my reading of reviews and developer statements.

**The world talks back.** FM's designers found that players spent most of their time in the inbox ([Sports Interactive](https://footballmanager.com/fm26/features/fm26s-reimagined-user-interface)). In FM27 the scout's report sits inside the message and you can act on it there ([Sports Interactive](https://www.footballmanager.com/fm27/features/fm27-clearer-interface-smoother-navigation)). They also tried chat-style messages and went back to email on a laptop, because it suited the manager's job better ([Inven Global](https://www.invenglobal.com/articles/23673/fm26-developer-why-we-had-to-change-the-ui)). The lesson is to keep one believable fiction: you are at a desk, doing a job.

**The world remembers.** Front Office Football keeps an almanac with a section for every franchise and season ([Steam](https://store.steampowered.com/app/2633170)). Basketball GM, a browser game, shows who each traded pick became and lists the most lopsided trades ([ZenGM](https://zengm.com/blog/tag/ui/)). A simulation's raw events are not yet stories, though. Dwarf Fortress co-creator Tarn Adams makes the point that nobody will read hundreds of thousands of events, so the game has to compose them into small stories ([Game Rant](https://gamerant.com/dwarf-fortress-interview-evolution-after-release/)).

**Big days look different.** FM21 added a pre-match meeting, TV-style line-ups, a trophy podium and an end-of-season review ([FourFourTwo](https://www.fourfourtwo.com/us/features/football-manager-interaction-matchday-and-recruitment-updated-for-the-2021-edition)). When FM27 shipped without the season review, a critic missed the pause it gave ([games.gg](https://games.gg/football-manager-27/review/)). A reviewer of the wrestling sim TEW 2020 complained that show results had lost their large type and big grades ([GM Games](https://gmgames.org/total-extreme-wrestling-2020-tew2020/review/)). **Shrink the result and people feel the loss.**

**The player performs the moment.** This has the best experimental support, although it comes from food and drink, in small groups. A short fixed ritual raised enjoyment, doing it yourself beat watching, and a delay before the payoff helped ([Vohs et al. 2013](https://carlsonschool.umn.edu/sites/carlsonschool.umn.edu/files/2026-01/vohs-et-al-2013-rituals-enhance-consumption.pdf)). Your rule that results stay hidden until you ask is already half of a ritual like that. What is missing is the payoff.

Ceremony can also fail. FM's press conferences were called clunky in 2011 ([bit-tech](https://www.bit-tech.net/reviews/gaming/pc/football-manager-2012-review/2/)) and were still repetitive in FM27 ([TheSixthAxis](https://www.thesixthaxis.com/?p=478364)). Rare and specific beats frequent and generic.

## Your game treats a title like a settings change

This diagnosis comes from reading your code and playing scratch copies of the league, not your live one. It did not cover phone screens, a natural playoff run or a full game at normal speed.

The interface is clean, honest and readable. **Its main fault is that everything has the same importance.** Nearly every screen is white panels, thin borders and system text, and the largest type in the two main style sheets, 32 pixels, is a player's rating ([app.css](../footballsim/app/app.css)). These are the most telling examples:

| Moment | What happens now | What is lost |
|---|---|---|
| You finish watching your game | Home moves on to next week, and the result is just a row in the schedule ([app.js](../footballsim/app/app.js)) | The payoff for all that suspense |
| The final play | The viewer stops on a caption such as "Kneel" beside a "Restart" button ([game_viewer.html](../footballsim/game_viewer.html)) | An ending |
| You win the title | "You are the champions!" in bold body text, in the same panel as any week ([app.js](../footballsim/app/app.js)) | The best moment in the game |
| You cut a star | Theo Castellano, rated 85 with 8 rushing touchdowns in 3 games, went straight to a division rival. The dialog gave the $1.4M saving and the release rules, but nothing about who he was ([app.js](../footballsim/app/app.js)) | The football and human cost |
| Your quarterback leaves | Franklin Blaylock signed with Miami for $128.0M, and the news line never said he had been yours ([office.py](../footballsim/league/office.py)) | The sting |
| You want a free agent | The page tells you to type a terminal command ([page.html](../footballsim/league/page.html)) | The illusion of being a GM |

Two deeper gaps sit under those moments.

**The game forgets.** The league holds one season at a time, and starting the next one replaces its results and player statistics ([league.py](../footballsim/league/league.py)). Champions, earned Weapons and news lines survive, but not the scores, the leaders or your own record.

**Little is at risk.** There is no owner, no expectations and no job to lose, and you can switch teams freely at any time ([turns.py](../footballsim/league/turns.py)). No typeface can fix that.

The encouraging part is that **your simulation already produces the stories; the screens just don't tell them**. In one scratch season, 147 of 285 games finished within 8 points and 18 went to overtime. One player ran for 345 yards in a single game, and no screen mentioned it. The champions won their last three games 14-13, 32-29 and 34-27, and the end screen gave only their name. The game also stores coach personalities, rival GMs' traits, player wishes, former teams and 38 kinds of per-game statistics, most of them barely shown ([coach.py](../footballsim/game/coach.py), [gms.py](../footballsim/league/gms.py), [season.py](../footballsim/league/season.py)).

### What must be kept

- **Hidden results.** Standings, leaders and Weapon races already leave out your unseen game ([season_page.py](../footballsim/league/season_page.py)). Every new screen must do the same.
- **The game viewer.** It is the strongest screen and the only one with real tension. Add an opening and an ending around it.
- **Plain language and costs shown before you commit.** Add the football consequence beside the money.
- **Weapons, agent talks and skill bars with an average mark.** These are already original or dramatic.
- **Useful dense tables, and speed.** Ordinary weeks should stay quick.
- **Typed commands, offline play and nothing to install.** Buttons should be added alongside the commands, never instead of them.

## Choose a look that belongs to American football

You accepted a clean sports-app look in team colours earlier. Now that you miss the weight, it is worth reopening, but the decision is yours.

| Option | What it feels like | For | Against |
|---|---|---|---|
| A. Keep the sports app, add big moments | Today's look, with full-screen results, titles and history | Least work, nothing to relearn | Everyday screens may still feel generic |
| **B. The front office and the broadcast (recommended)** | Weekdays are club documents, Sundays are television | Distinct, and rooted in this sport | More design work, and needs restraint |
| C. A dark, FM-style skin | Closest to what you remember | Instantly familiar | Borrows someone else's identity, and small text is harder to read |

**I recommend B, built on top of A.** Nothing in A is wasted, and you can stop there if it already feels right. The research found no American football GM game that pairs depth with a distinctive, dignified look, although coverage was patchy, so B could also set yours apart.

On C, a review of the research found that dark screens generally read worse than light ones, especially with small text ([Nielsen Norman Group](https://www.nngroup.com/articles/dark-mode/)). Darkness is better saved for game day, where your viewer already uses it.

**On weekdays, you are in the building.** Real front offices have their own visual language. Many teams keep a wall depth chart that grades each player by colour, with plus and minus marks and an arrow for rising or falling ([The Ringer](https://www.theringer.com/nfl/2017/8/24/16195480/life-of-pro-scouts)). Draft rooms use a wall of positions across and grades down ([NFL.com](https://www.nfl.com/news/what-goes-on-inside-draft-war-rooms-shapes-the-nfl-landscape-09000d5d80fdd012)). Your roster could open on that depth chart, with the full table one click away. Keep the table: when Football GM replaced a simple roster table with a richer panel, many users preferred the old one and the developer brought it back ([ZenGM](https://zengm.com/blog/2026/12/old-roster-composition/)). In that real system red marks a solid starter, which would confuse most players, so use a letter grade with a blue-to-orange scale.

**On Sundays, you are on television.** Use huge scores, team initials in team colours, and a dark stage. Fox's 2025 scoreboard did this without logos. One design writer came to admire it, while warning that similar team colours could be confused ([Daring Fireball](https://daringfireball.net/2025/02/fox_new_scorebug_graphic_design)). It suits invented teams because it needs no artwork.

A few style rules, which are taste and not evidence, would hold it together:

- One neutral background and one team accent, plus a muted gold used only for titles, records and awards.
- A serif typeface for what the world says (letters, headlines, history) and the current plain one for tables and buttons. Fonts already on the computer keep it working offline.
- One dominant item per screen instead of a grid of equal cards.
- Invented history: founding years, a trophy name, simple crests drawn in code, and rivals.

A quick check for any screen: if you swapped the team names for sales figures and it still made sense, it is too generic.

## Build in this order, starting with the archive

The order reflects feeling gained for effort. The sizes are relative judgments, not measured estimates.

| Phase | What to build | Why now | Size |
|---|---|---|---|
| **1. Save history** | A permanent summary of every season, plus a record of each of your games | Seasons are being lost | Small to medium |
| **2. Deliver the payoff** | A result screen, a real ending in the viewer, and a season review | Biggest gain in feeling | Medium |
| **3. Make decisions matter** | Better cut and trade dialogs, free agent offers in the browser, and a desk-style Home | Fixes the daily routine | Medium |
| **4. Apply the chosen look** | Option A or B, tried on one screen first | Safer once the content exists | Medium |
| **5. Add risk** | Owner expectations, job security, press, and later retirement and a Hall of Fame | The deepest weight, and the most new rules | Large |

### Phase 1: save each season before it is lost

**Save when you click "Start the offseason", before the game releases players and clears its weekly line-ups.** Both the last season's results and the full rosters still exist at that moment ([turns.py](../footballsim/league/turns.py), [market.py](../footballsim/league/market.py)). Keep the final standings, playoff scores, league leaders, awards, every player's season totals, your record, and who arrived and left.

If your league is already in the spring, last season's results can still be rescued, because they are only replaced when the new season begins. The old line-ups will be gone by then. Existing saves must still load after this change, so back up the save folder and test on a copy first.

Two additions are worth making at the same time:

- **Keep a written "game book" for each of your games:** score by quarter, key plays and best performers. Replays are not a safe archive, because the game refuses to show one if a later version of the simulator gives a different score ([turns.py](../footballsim/league/turns.py)).
- **Store news with player and team identities, not just finished sentences.** Then every name can become a link and each player can have a timeline.

A simple History page is enough to begin with. It is finished when you can play two seasons and still open the first.

### Phase 2: give games and seasons an ending

After "Done watching: show the result" or "Just tell me the result", open a full screen in this order: **final score, then the story, then the numbers**. An invented example: "Milwaukee 34, Buffalo 37. Third loss in a row." Then the turning point, the best player on each side, what it did to the standings, and a button to the game book. The game already has a formula for the chance to win, which coaches use for decisions ([coach.py](../footballsim/game/coach.py)), so it could help pick the turning point. Show that only after the result is revealed.

Build a reusable pattern for the rare moments: clear the screen, let the player do one deliberate thing, pause briefly, reveal, then record it permanently. Save it for taking a team, winning a title, one of your players earning a Weapon, and closing a season. Every one must be skippable. The season review should show your record, your defining game, your best player, who left, and the champion's path.

### Phase 3: show the human and football cost

Add what the player means to the team beside the cap saving and the release rules. For Castellano, that could read: "Rated 85. 8 rushing touchdowns in 3 games. Saves $1.4M. Any team can sign him, including your division rivals." Name the former team whenever someone leaves. Put the person before the asset in the player window: what he wants, where he has been, and what he has done for you.

Let players sign free agents and propose trades with buttons, and take the terminal instructions off the page while the commands keep working. Allow trade offers to be refused, and clear offers for players who have been released.

Then turn Home into a desk: one lead story, the next opponent with the stakes, and messages from named GMs, agents and your coach. Limit headlines to the top one to three, and make every one link to its player or game.

### Phase 4: test the look before committing

Build the result screen and the Roster page in both A and B, use each for a few weeks, and choose. Fix readability whichever you pick: Milwaukee's white-on-gold header has a contrast of about 3.2, below the 4.5 accessibility standard for normal text ([W3C](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)). Sound can wait. If you add it, keep it optional and limited to a few effects.

### Phase 5: put something at stake

Your design document already plans owners, press and legacy ([football_sim_design.md](../football_sim_design.md)). Start small, with one owner goal each season and a verdict in the season review. Leave the Hall of Fame until aging and retirement exist, because careers have no ending without them.

## Conclusion

FM's sacredness was never mainly in its skin, which changed often. It built up as the game kept a record of what people had done. That is good news for a solo builder, because memory is mostly text and saved data, not expensive graphics. It also means the game can grow its own nostalgia, but only from the first season it remembers.

You can test this cheaply. After Phase 2, play a season and ask yourself a week later which games you remember. If you can name three, the direction is working. If you can't, the answer is probably higher stakes, not more decoration.
