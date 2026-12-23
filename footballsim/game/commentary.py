"""Somebody calling the game. Works from the logs, in order, and only ever knows what has happened by the moment
he speaks: a line at second 2.1 uses nothing from second 2.2. It has its own random generator, so it cannot change a
game, and the same game is always called the same way."""
from __future__ import annotations

import random
import re
from collections import Counter, defaultdict, deque

from .box_score import credits, nullified, what_happened
from .deeds import play_deeds
from .simulator import Game, PlayRecord

CALM, BIG, HUGE = 0, 1, 2
LEAD = 1.7          # seconds the teams stand still while something is said before the snap
SCENE = 2.6         # and when the game is introduced
QUIET = 6           # plays between two remarks about the season
GAP = 0.9           # a line stays up at least this long
NEXT = 1.9          # from what happened to what it means
READ = 1.8          # the last line stays up this long
WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten"}
NTH = {2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth", 7: "seventh"}

SAY = {
    # before the snap
    "third_long": ["Third and {n}. {T} needs a big one here.", "Third and long, {n} to go.", "It's third and {n}. The crowd gets up.", "{T} faces third and {n}."],
    "third_short": ["Third and {n}. Just needs to move the chains.", "Third and short.", "Third and {n} for {T}.", "{T} just needs a yard or two."],
    "third_mid": ["Third and {n}.", "Big third down here, {n} to go.", "{T} needs {n} on third down.", "Third and {n} for {T}."],
    "fourth_go": ["Fourth and {n}, and they're going for it!", "They're leaving the offense out there. Fourth and {n}.", "No kick here. {T} goes for it on fourth and {n}."],
    "goal": ["First and goal, {T}.", "{T} is knocking on the door.", "Goal to go for {T}."],
    "red": ["{T} is inside the twenty.", "{T} is in the red zone now.", "{T} is closing in."],
    "new_drive": ["{T} takes over {spot}.", "{T} starts {spot}.", "Here comes the {T} offense, {spot}.", "First and ten for {T}, {spot}."],
    "backed_up": ["{T} is backed up near its own goal line.", "Not much room for {T} here. Its own end zone is right behind it."],
    "late_behind": ["{left} left, and {T} is down {down}.", "{T} trails by {down} with {left} to play.", "Down {down} with {left} to go. {T} has to move."],
    "late_level": ["Tied, with {left} to play.", "All even with {left} left."],
    "late_ahead": ["{T} leads by {up} with {left} left. A first down would hurt.", "{left} to go, and {T} is protecting a {up}-point lead."],
    "last_chance": ["Fourth and {n}. This could be the game.", "It all comes down to this. Fourth and {n}."],
    "fg_try": ["{K} lines up from {n} yards.", "In comes {K} for a {n}-yard try.", "It'll be a {n}-yard attempt for {K}."],
    "fg_long": ["{K} is going to try this from {n}. That's a long way.", "A {n}-yarder. {K} has to get all of it."],
    "two_try": ["{T} is going for two!", "They want two points. The offense stays out."],
    "onside_pre": ["Everybody knows what's coming here.", "Watch for the onside kick."],
    # while it runs
    "handoff": ["{who} takes the handoff.", "Handed to {who}.", "{who} gets the ball.", "It goes to {who}.", "{who}, {way}.", "Give to {who}."],
    "fake": ["Play fake.", "Fakes the handoff.", "Fake to the back."],
    "pressure": ["Here comes {who}!", "{who} is closing in!", "Pressure from {who}!", "The pocket is breaking down."],
    "scramble": ["{Q} takes off!", "{Q} is on the move!", "Nobody open. {Q} runs for it.", "{Q} pulls it down and goes!", "{Q} escapes the pocket!", "Here goes {Q}!"],
    "throw": ["Looks for {who}.", "Throws to {who}.", "{Q} fires to {who}.", "Going to {who}."],
    "throw_deep": ["He's going deep for {who}!", "{Q} lets it fly for {who}!", "Deep ball, looking for {who}!"],
    "catch": ["{who} has it.", "Caught by {who}.", "{who} pulls it in.", "Complete to {who}."],
    "catch_tight": ["{who} hangs on in traffic!", "What a grab by {who}!", "{who} takes it away from the defender!"],
    "miss": ["{who} slips one tackle.", "Makes a man miss!", "{by} whiffs on it!", "{who} is still on his feet."],
    "miss_more": ["Another one misses! {who} is still going!", "They can't bring {who} down!", "{who} shakes off another!"],
    "loose": ["{who} is loose!", "There's daylight for {who}!", "{who} has room to run!", "Look at {who} go!"],
    "gone": ["He could go all the way!", "There's nobody in front of him!", "{who} is flying!"],
    "fumble": ["The ball is out!", "Fumble! It's on the ground!", "He loses it!"],
    "picked": ["Picked off! {who} has it!", "Intercepted by {who}!", "Oh, that's intercepted! {who}!"],
    "return": ["{who} has it and here he comes.", "{who} brings it out.", "{who} looks for a lane."],
    "return_big": ["{who} finds a crease!", "{who} is past the first wave!", "Watch out! {who} has blockers!"],
    "kick_up": ["The kick is up...", "It's on its way..."], "punt_up": ["And it's away.", "{K} gets it off."], "kickoff": ["{K} kicks it away.", "And the kick is in the air."],
    "blocked": ["It's blocked!", "They got a hand on it! Blocked!"], "muff": ["He dropped it! It's loose!", "Muffed!"],
    "onside": ["It's an onside kick!"], "weapon": ["That's {weapon} for you.", "There's {weapon} at work."],
    # what it came to
    "run_loss": ["{by} drops {who} for a loss of {n}.", "Nothing there. {who} goes backward, a loss of {n}.", "{by} is in the backfield. That's a loss of {n}.", "{who} is swallowed up behind the line."],
    "run_none": ["{by} stops it cold. {gain}.", "No room. {gain} for {who}.", "{by} fills the hole. {gain}.", "{who} runs into a wall. {gain}."],
    "run_some": ["{who} picks up {n}.", "{gain} for {who} before {by} brings him down.", "{who} gets {n}. {by} on the tackle.", "A gain of {n} for {who}."],
    "run_good": ["Good running from {who}. {gain}.", "{who} finds a seam and gets {n}.", "{who} rips off {n} before {by} gets there.", "Nice hole there, and {who} takes it for {n}."],
    "run_big": ["What a run by {who}! {gain}!", "{who} breaks it for {n}!", "{gain} on the ground for {who}!"],
    "pass_short": ["{who} is stopped right away by {by}. {gain}.", "Short throw to {who}, and {by} is on him. {gain}.", "{gain} to {who}."],
    "pass_some": ["{Q} finds {who} for {n}.", "{gain} to {who}. {by} makes the tackle.", "{who} picks up {n} through the air.", "Nice throw by {Q}. {gain} to {who}."],
    "pass_good": ["{Q} hits {who} for {n}.", "{who} finds the soft spot. {gain}.", "Strike from {Q}! {who} for {n}."],
    "pass_big": ["Huge play! {Q} to {who} for {n}!", "{who} takes it {n} yards!", "{gain}! {Q} finds {who}!"],
    "dropped": ["{who} had it, and dropped it.", "Right off the hands of {who}.", "Oh, {who} has to catch that."],
    "broken": ["{by} knocks it away.", "Broken up by {by}.", "{by} gets a hand in there. Incomplete.", "Good coverage by {by}. No catch."],
    "batted": ["Batted down at the line by {by}.", "{by} gets a paw on it at the line!"],
    "away": ["{Q} throws it away.", "{Q} has nobody, and gets rid of it.", "{Q} heaves it toward the sideline, and lives to play another down."],
    "off": ["Incomplete, intended for {who}.", "It's off target for {who}.", "{Q} misses {who}."],
    "sack": ["{by} gets him! {Q} is sacked for a loss of {n}.", "Sacked! {by} brings down {Q}.", "{by} buries {Q}. A loss of {n}.", "Down goes {Q}! {by} with the sack."],
    "scrambled": ["{Q} gets {n} with his legs.", "{gain} for {Q} on the run.", "{Q} makes something out of nothing. {gain}."],
    "td_run": ["Touchdown, {T}! {who} runs it in!", "{who} is in! Touchdown, {T}!", "He's in there! {who} scores for {T}!"],
    "td_long": ["Touchdown, {T}! {who} goes {n} yards!", "He's gone! {n} yards for {who}! Touchdown, {T}!"],
    "td_pass": ["Touchdown, {T}! {Q} to {who}!", "{Q} finds {who} in the end zone! Touchdown, {T}!", "{who} hauls it in! Touchdown, {T}!"],
    "td_other": ["Touchdown, {T}! {who} takes it all the way back!", "He's going to score! Touchdown, {T}!"],
    "safety": ["Safety! Two points for {T}!"],
    "pick_end": ["{T} takes it away, {spot}.", "What a play by the {T} defense. It takes over {spot}."],
    "lost": ["{T} has recovered it!", "It's {T} ball!", "{T} comes up with the football!"],
    "kept": ["{T} falls back on it. That was close.", "They get it back. {T} keeps the ball."],
    "fg_good": ["It's good! Three points for {T}.", "Right down the middle. {K} makes it.", "{K} puts it through."],
    "fg_miss": ["No good! {why}", "He missed it! {why}", "{K} can't believe it. No good. {why}"],
    "xp_good": ["The extra point is good.", "{K} adds the extra point."], "xp_miss": ["The extra point is no good!", "He missed the extra point!"],
    "two_good": ["They got it! Two points for {T}!"], "two_bad": ["No! The two-point try fails."],
    "touchback": ["Touchback.", "That one goes into the end zone. Touchback."],
    "returned": ["{who} brings it back {to}.", "Stopped {spot}.", "{who} gets it {to}."], "returned_far": ["What a return by {who}! All the way {to}!"],
    "fair": ["Fair catch {spot}.", "{T} will start {spot}."], "downed": ["The coverage team downs it {spot}.", "It rolls dead {spot}."],
    "pinned": ["And {T} is pinned deep, {spot}.", "What a punt. {T} starts {spot}."],
    "onside_got": ["They got it! {T} has the ball!", "{T} recovers the onside kick!"], "onside_no": ["{T} covers it. That should do it.", "{T} jumps on it."],
    "knee": ["{Q} takes a knee.", "{Q} kneels down, and the clock runs."],
    "flag_back": ["But there's a flag. {foul} on {on}, and it's coming back.", "Hold on. {foul}, {on}. That play won't count.", "Flag on the field: {foul} on {on}."],
    "flag_add": ["And there's a flag. {foul} on {on} will add to it.", "{foul} on {on}, too. That's costly."],
    "flag_pre": ["{foul} on {on}.", "Whistle before the snap. {foul}, {on}.", "{foul}. That's on {on}."],
    # what it means
    "first": ["First down.", "That moves the chains.", "And that's a first down."], "third_made": ["He got enough. First down, {T}!", "They convert! First down, {T}."],
    "third_failed": ["Short of the marker. Fourth down.", "The defense holds. Fourth down.", "And that brings up fourth down."],
    "fourth_failed": ["They stop them on fourth down! {O} takes over!", "Turnover on downs! {O} ball!"], "fourth_made": ["They got it on fourth down!", "It works! {T} keeps the ball!"],
    "lead_new": ["{T} takes the lead, {score}.", "That puts {T} in front, {score}."], "lead_more": ["{T} leads {score}.", "It's {score}, {T}."],
    "level": ["And we're tied at {tie}.", "It's all even, {tie} apiece."], "closer": ["That makes it {score}.", "{T} still trails, {score}."],
    "run_total": ["That's {n} rushing yards for {who} today.", "{who} is up to {n} yards on the ground."], "catch_total": ["{who} has {n} receiving yards now.", "That's {n} yards through the air for {who}."],
    "pass_total": ["{who} has thrown for {n} yards."], "td_more": ["That's his {nth} touchdown of the day.", "{who} now has {n} touchdowns."], "sack_more": ["That's his {nth} sack.", "{who} has {n} sacks today."],
    "pick_more": ["That's his {nth} interception of the day!"], "streak": ["That's {n} unanswered points for {T}.", "{T} has scored the last {n} points."],
    "punts": ["That's {n} punts in a row for {T}.", "Nothing is working for {T} right now. {N} straight punts."],
    "quarter": ["That's the end of the {nth} quarter. {score}."], "half": ["That's halftime. {score}."], "to_ot": ["We're going to overtime!"],
    "over": ["And that's the game! {T} wins, {score}.", "It's over! {T} wins it, {score}."], "over_close": ["It's over! {T} survives, {score}!", "That's it! {T} holds on, {score}!"],
    "over_ot": ["It's over in overtime! {T} wins, {score}!"], "over_tie": ["And it ends in a tie, {tie} apiece."],
    # the season so far
    "hello_week": ["{A} at {T}. Welcome to week {n}.", "Week {n}, and it's {A} at {T}."], "hello_first": ["Welcome to the new season! {A} at {T}."],
    "hello_round": ["{A} at {T}, in the {round}."], "hello_final": ["This is the {round}. {A} against {T}, for everything."],
    "records": ["{T} is {r}, {A} is {q}.", "{T} comes in at {r}, {A} at {q}."], "records_same": ["Both teams are {r}."],
    "loser_out": ["The winner plays on. The loser goes home.", "Win tonight or the season is over."],
    "streak_go": ["{T} is going for its {nth} straight win.", "{T} has won {n} in a row coming in."], "skid": ["{T} has lost {n} in a row, and needs this one badly.", "{T} is trying to end a {n}-game losing streak."],
    "met": ["{W} won the first meeting this season, {score}.", "These two have met before this season. {W} won, {score}."], "met_past": ["{W} won the last time they met, {score}."],
    "met_round": ["{W} beat {L} in the {round} {when}. {L} hasn't forgotten."], "rivals": ["A division game, and those always mean a little more.", "Division rivals, so expect a tough one."],
    "race": ["First against second in the {where}. A lot is riding on this."], "bubble": ["{T} is fighting for a playoff spot, and can't afford a loss."], "top": ["{T} holds the best record in its conference right now."],
    "attack": ["{T} came in with the {nth}-best offense in the league by points.", "Only {n} teams score more than {T}."], "attack_1": ["Nobody in the league scores more than {T}."],
    "stingy": ["{T} has the {nth}-best scoring defense in the league.", "Only {n} teams give up fewer points than {T}."], "stingy_1": ["Nobody gives up fewer points than {T}."],
    "form": ["{who} had {n} {what} last time out.", "Remember, {who} is coming off {n} {what}.", "{who} brought some form into this one: {n} {what} in the last game."], "leads": ["{who} leads the league with {n} {what}.", "Nobody has more {what} this season than {who}, with {n}."],
    "chase": ["{who} is chasing {weapon}. He has {n} {what} so far.", "Watch {who}. With {n} {what}, he could earn {weapon} this season."],
    "old_team": ["{who} used to play for {O}. He'd love a big day against his old team.", "A familiar face for {O}: {who} was on that team before."],
    "season_total": ["That's {n} {what} for {who} this season!", "{who} has reached {n} {what} for the season!"],
    "season_yards": ["{who} goes past {n} {what} for the season!", "That puts {who} over {n} {what} this season!"], "season_best": ["That's the most {what} by anybody in a game this season!"],
    "mark": ["{who} has done enough for {weapon} now! {n} {what}!", "{n} {what} for {who}. That's the mark for {weapon}!"],
    "now_streak": ["That's {n} straight wins for {T}.", "{T} has now won {n} in a row."], "now_skid": ["That's {n} losses in a row for {T}."], "skid_over": ["{T} ends its losing streak at {n}."], "streak_over": ["{T}'s winning streak ends at {n}."],
    "now_record": ["{T} moves to {r}. {A} falls to {q}.", "{T} is now {r}, and {A} is {q}."], "through": ["{T} is on to the {round}!", "{T} will play in the {round}!"], "out": ["And for {T}, the season is over."],
    "title": ["{T} has won it all! {T} is the champion!", "The title goes to {T}! What a season!"],
    "hello": ["{A} at {T}. Welcome to the game."], "hello_star": ["Keep an eye on {who}. He has {weapon}.", "The one to watch for {T} is {who}."],
}
WAYS = {"inside_zone": "up the middle", "outside_zone": "to the outside", "power": "behind his guards", "counter": "on the counter"}
FOULS = {"face_mask": "face mask", "roughing_passer": "roughing the passer", "unnecessary_roughness": "unnecessary roughness"}
PENALTY = {**FOULS, "offensive_interference": "offensive pass interference"}


def pack_commentary(game: Game, story: dict | None = None) -> list[dict]:
    """For each play: {"lead", "hold", "lines": [[second, words, how big, team or -1]]}
    `story` is what he knows about the season, from league/briefing.py."""
    teller = Commentator(game, story)
    return [teller.call(p, i == len(game.plays) - 1) for i, p in enumerate(game.plays)]


class Commentator:
    def __init__(self, game: Game, story: dict | None = None):
        self.game, self.story = game, story
        self.notes = list(story["notes"]) if story else []
        self.men = {m.id: m for t in game.teams for m in (*t.players, *t.roster.values())}
        self.deeds: dict[int, Counter] = defaultdict(Counter)
        self.rng = random.Random(f"commentary-{game.teams[0].name}-{game.teams[1].name}")
        self.recent: dict[str, deque] = defaultdict(lambda: deque(maxlen=2))
        self.totals: dict[int, Counter] = defaultdict(Counter)
        self.names = [t.city or t.name for t in game.teams]
        if self.names[0] == self.names[1]:
            self.names = [t.name for t in game.teams]
        # Teammates with one last name get their first names too.
        self.shared: set[str] = set()
        for t in game.teams:
            last = Counter(m.name.split()[-1] for m in {m.id: m for m in t.roster.values()}.values())
            self.shared |= {n for n, count in last.items() if count > 1}
        self.punts = [0, 0]
        self.run = [None, 0]            # who scored last, and how many in a row
        self.drive: int | None = None   # who had the ball on the last play from scrimmage
        self.red = False
        self.talked = 0                 # plays since something was said before a snap
        self.shown: set[int] = set()    # whose Weapon was mentioned
        self.started = False
        self.quarter = 1
        self.placed = False             # did the last line say where the next play starts?

    # --- words ------------------------------------------------------------

    def say(self, key: str, **words) -> str:
        """Never the same phrase twice in a short time."""
        usable = [i for i, _ in enumerate(SAY[key]) if i not in self.recent[key]] or list(range(len(SAY[key])))
        # A phrase that needs a name we do not have is no use.
        usable = [i for i in usable if not any("{" + k + "}" in SAY[key][i] and not v for k, v in words.items())] or \
                 [i for i, s in enumerate(SAY[key]) if not any("{" + k + "}" in s and not v for k, v in words.items())] or usable
        i = self.rng.choice(usable)
        if len(SAY[key]) > 2:
            self.recent[key].append(i)
        text = SAY[key][i].format(**{k: v or "the defense" for k, v in words.items()})
        return re.sub(r"(^|[.!?] )([a-z])", lambda m: m[1] + m[2].upper(), text)

    def name(self, man) -> str:
        last = man.name.split()[-1]
        return man.name if last in self.shared or last == man.name else last

    def score(self, s, team: int | None = None) -> str:
        """The better score first, as people say it."""
        a, b = sorted(s.score, reverse=True)
        return f"{a}–{b}"

    def full_score(self, s) -> str:
        first = 0 if s.score[0] >= s.score[1] else 1
        return f"{self.names[first]} {s.score[first]}, {self.names[1 - first]} {s.score[1 - first]}"

    def spot(self, s) -> str:
        """Where a team has the ball, after a verb."""
        x = round(s.ball_on)
        return "at midfield" if x == 50 else f"at its own {max(1, x)}" if x < 50 else f"at the {self.names[s.defense]} {max(1, 100 - x)}"

    @staticmethod
    def gain(yards: int) -> str:
        return "no gain" if yards == 0 else f"{'a loss of ' if yards < 0 else ''}{abs(yards)} yard{'' if abs(yards) == 1 else 's'}"

    @staticmethod
    def left(s) -> str:
        t = int(s.clock)
        return f"{t} seconds" if t < 60 else f"{t // 60}:{t % 60:02d}"

    # --- one play ---------------------------------------------------------

    def call(self, p: PlayRecord, last: bool) -> dict:
        b, a = p.before, p.after
        end = (len(p.log.frames) - 1) * 0.1 if p.log and p.log.frames else p.log.end_time if p.log else 0.0
        # A ball thrown away is over when he lets go. The rest of the film only shows where it went.
        film, end = end, p.log.end_time if p.log and p.log.end_reason == "throw_away" else end
        who = lambda id: self.name(self.game.player(p, id)[2])
        opening = []
        if b.quarter != self.quarter:       # it ran out between two plays
            opening.append(self._quarter_over(b))
        self.quarter = a.quarter
        if not self.started and self.story:
            self.started = True
            opening += self._introduction()
        elif before := self._before(p, who):
            opening.append(before)
        during = self._during(p, who) if p.log else []
        for team, spot, stat, amount in credits(self.game, p):
            self.totals[self.game.teams[team].roster[spot].id][stat] += amount
        if self.story and p.log:
            for team, spot, stat, amount in play_deeds(self.game, p):
                self.deeds[self.game.teams[team].roster[spot].id][stat] += amount
        result, after = self._result(p, who), self._after(p, who, last)
        if result[1] < HUGE and (late := next((x for x in during if x[2] == HUGE and x[0] > end - 0.55), None)):
            after = [result, *after][:2]        # it happened at the very end, so there was no time to say it before
            result = tuple(late[1:])
        pause = SCENE if len(opening) > 2 else LEAD
        lead = pause * len(opening)
        lines = [[round(pause * i - lead, 2), *line] for i, line in enumerate(opening)]
        kept: list[list] = []
        for line in sorted(during, key=lambda x: x[0]):
            if line[0] > end - 0.55:
                continue        # what it came to is about to be said
            if kept and line[0] - kept[-1][0] < GAP:
                if line[2] <= kept[-1][2]:
                    continue
                kept.pop()
            kept.append(line)
        lines += kept + [[round(end, 2), *result]]
        t = end
        for line in after:
            t += NEXT
            lines.append([round(t, 2), *line])
        hold = max(0.6, t - film + READ) + (1.2 if lines[-1][2] == HUGE or result[1] == HUGE else 0)
        self._remember(p)
        return {"lead": round(lead, 2), "hold": round(hold, 2), "lines": lines}

    def _remember(self, p: PlayRecord) -> None:
        b, a = p.before, p.after
        self.red = b.phase == "play" and a.phase == "play" and a.offense == b.offense and b.ball_on >= 80
        self.drive = b.offense if b.phase == "play" and a.offense == b.offense and a.phase == "play" else None
        if p.kind == "punt":
            self.punts[b.offense] += 1
        self.placed = a.offense != b.offense and a.phase == "play" and p.log is not None and p.log.end_reason != "touchback" and b.down != 4 \
            or p.kind in ("punt", "kickoff") and p.log is not None and p.log.end_reason != "touchback"
        for t in (0, 1):
            got = a.score[t] - b.score[t]
            if got:
                self.punts[t] = 0
                self.run = [t, self.run[1] + got if self.run[0] == t else got]

    # --- before the snap --------------------------------------------------

    def _before(self, p: PlayRecord, who) -> tuple | None:
        b, me = p.before, p.before.offense
        T = self.names[me]
        line = self._worth_saying(p, b, me, T, who)
        self.talked = 0 if line else self.talked + 1
        return (line[0], line[1], me) if line else None

    def _worth_saying(self, p, b, me, T, who) -> tuple | None:
        if not self.started:
            self.started = True
            return self.say("hello", A=self.names[1], T=self.names[0]), CALM
        if p.kind == "foul":
            return None
        if p.kind == "onside":
            return self.say("onside_pre"), BIG
        if p.kind == "two_point":
            return self.say("two_try", T=T), BIG
        if p.kind == "field_goal":
            n = round(117 - b.ball_on)
            return self.say("fg_long" if n >= 50 else "fg_try", K=who("K"), n=n), CALM
        if b.phase != "play" or p.kind in ("kneel", "punt"):
            return None
        n, late = max(1, round(b.distance)), b.quarter >= 4 and b.clock <= 240
        if b.down == 4:
            decisive = late and -8 <= b.lead < 0
            return self.say("last_chance" if decisive else "fourth_go", n=n, T=T), BIG
        if late and self.drive != me and abs(b.lead) <= 8:
            left = self.left(b)
            return (self.say("late_behind", left=left, down=-b.lead, T=T) if b.lead < 0 else self.say("late_level", left=left) if b.lead == 0
                    else self.say("late_ahead", left=left, up=b.lead, T=T)), BIG
        if b.down == 3:
            return self.say("third_long" if n >= 9 else "third_short" if n <= 2 else "third_mid", n=n, T=T), CALM
        if self.drive != me:
            star = next((m for m in self.game.teams[me].roster.values() if m.weapon and m.id not in self.shown and m.position.value in ("QB", "RB", "WR", "TE")), None)
            if star:
                self.shown.add(star.id)
                return self.say("hello_star", who=self.name(star), weapon=star.weapon, T=T), CALM
            return (self.say("new_drive", T=T, spot=self.spot(b)), CALM) if not self.placed else None
        if b.ball_on >= 80 and not self.red:
            return self.say("goal" if b.distance >= 100 - b.ball_on - 0.5 else "red", T=T), CALM
        if b.ball_on <= 5:
            return self.say("backed_up", T=T), CALM
        if b.quarter == 4 and b.clock <= 120 and abs(b.lead) <= 8 and self.talked >= 2:
            return (self.say("late_behind", left=self.left(b), down=-b.lead, T=T) if b.lead < 0 else
                    self.say("late_level", left=self.left(b)) if b.lead == 0 else self.say("late_ahead", left=self.left(b), up=b.lead, T=T)), CALM
        return self._remark(me) if self.talked >= QUIET and not late else None

    # --- the season -------------------------------------------------------

    def _introduction(self) -> list[tuple]:
        """Who, where, how they stand, and what is special about today."""
        s, (T, A) = self.story, self.names
        home, away = s["teams"]
        dash = lambda record: record.replace("-", "–")
        if s["round"] == "League Championship":
            out = [(self.say("hello_final", A=A, T=T, round=s["round"]), BIG, -1)]
        elif s["round"]:
            out = [(self.say("hello_round", A=A, T=T, round=self._round(s["round"])), BIG, 0)]
        else:
            out = [(self.say("hello_first", A=A, T=T) if s["week"] == 1 else self.say("hello_week", A=A, T=T, n=s["week"]), CALM, 0)]
        if home["games"] and away["games"]:
            out.append((self.say("records_same", r=dash(home["record"])) if home["record"] == away["record"] else
                        self.say("records", T=T, A=A, r=dash(home["record"]), q=dash(away["record"])), CALM, -1))
        return out + self._stakes()[:2]

    @staticmethod
    def _round(name: str) -> str:
        return name if "Championship" in name else f"{name} round"

    def _stakes(self) -> list[tuple]:
        """What makes this one matter, the most important first."""
        s, out = self.story, []
        last = s["round"] == "League Championship"
        if s["round"] and not last:
            out.append((self.say("loser_out"), BIG, -1))
        for i in (0, 1):
            t = s["teams"][i]
            n = int(t["streak"][1:] or 0) if t["streak"] else 0
            if n >= (3 if t["streak"][:1] == "L" else 2) and not s["round"]:
                key = "streak_go" if t["streak"][0] == "W" else "skid" if t["streak"][0] == "L" else None
                if key:
                    out.append((self.say(key, T=self.names[i], n=WORDS.get(n, n), nth=NTH.get(n + 1, f"{n + 1}th")), CALM, i))
        if m := s["met"]:
            if m["home"] != m["away"]:
                w = 0 if m["home"] > m["away"] else 1
                score = f"{max(m['home'], m['away'])}–{min(m['home'], m['away'])}"
                words = {"W": self.names[w], "L": self.names[1 - w], "score": score, "round": self._round(m["round"]) if m["round"] else "",
                         "when": m["when"] if m["when"] == "last year" else f"in {m['when']}"}
                line = self.say("met", **words) if m["when"] == "season" else self.say("met_round", **words) if m["round"] else self.say("met_past", **words)
                out.insert(1 if s["round"] and not last else 0, (line, CALM, w))
        home, away = s["teams"]
        if not s["round"] and s["week"] >= 5:
            if s["division"] and {home["place"], away["place"]} == {1, 2}:
                out.insert(0, (self.say("race", where=home["where"]), BIG, -1))
            elif s["week"] >= 13:
                out += [(self.say("bubble", T=self.names[i]), CALM, i) for i, t in enumerate(s["teams"]) if 6 <= t["seed"] <= 10]
            out += [(self.say("top", T=self.names[i]), CALM, i) for i, t in enumerate(s["teams"]) if t["seed"] == 1 and s["week"] >= 8]
        if s["division"] and not s["round"]:
            out.append((self.say("rivals"), CALM, -1))
        return out

    def _remark(self, me: int) -> tuple | None:
        """Something about the season for a quiet moment, about whoever is on the field."""
        if not self.story:
            return None
        attack = ("QB", "RB", "WR", "TE")
        for note in self.notes:
            kind, team, id, words = note
            man = self.men.get(id)
            if man and (team == me) == (man.position.value in attack) and any(m.id == id for m in self.game.teams[team].roster.values()):
                self.notes.remove(note)
                return self.say(kind, who=self.name(man), O=self.names[1 - team], **words), CALM
        s = self.story["teams"]
        if s[0]["games"] >= 4:
            for side, field, key in ((me, "attack", "attack"), (1 - me, "defense", "stingy")):
                rank = s[side][field]
                if rank <= 5 and (side, field) not in self.shown:
                    self.shown.add((side, field))
                    return (self.say(f"{key}_1", T=self.names[side]) if rank == 1 else
                            self.say(key, T=self.names[side], nth=NTH[rank], n=WORDS[rank - 1])).replace("Only one teams score", "Only one team scores").replace("Only one teams give", "Only one team gives"), CALM
        return None

    def _what_now(self, a) -> list[tuple]:
        """What the result means for both of them."""
        s = self.story
        if not s:
            return []
        tie, w = a.score[0] == a.score[1], 0 if a.score[0] > a.score[1] else 1
        won, lost = s["teams"][w], s["teams"][1 - w]
        W, L = self.names[w], self.names[1 - w]
        if s["round"]:
            rounds = ("Wild Card", "Divisional", "Conference Championship", "League Championship")
            i = rounds.index(s["round"])
            return [(self.say("title", T=W), HUGE, w)] if i == 3 else [(self.say("through", T=W, round=self._round(rounds[i + 1])), BIG, w), (self.say("out", T=L), CALM, 1 - w)]
        if tie:
            return []
        rec = lambda t, up: f"{t['wins'] + up}–{t['losses'] + (not up)}" + (f"–{t['ties']}" if t["ties"] else "")
        out = [(self.say("now_record", T=W, A=L, r=rec(won, True), q=rec(lost, False)), CALM, w)]
        run, skid = (int(t["streak"][1:]) if t["streak"] else 0 for t in (won, lost))
        up, down = won["streak"][:1], lost["streak"][:1]
        if up == "W" and run >= 2:
            out.append((self.say("now_streak", n=WORDS.get(run + 1, run + 1), T=W), CALM, w))
        elif up == "L" and run >= 3:
            out.append((self.say("skid_over", n=WORDS.get(run, run), T=W), CALM, w))
        elif down == "W" and skid >= 3:
            out.append((self.say("streak_over", n=WORDS.get(skid, skid), T=L), CALM, 1 - w))
        elif down == "L" and skid >= 2:
            out.append((self.say("now_skid", n=WORDS.get(skid + 1, skid + 1), T=L), CALM, 1 - w))
        return out

    def _season_numbers(self, p, got: dict, where: dict) -> list[tuple]:
        """Totals for the year, the best day of the year, and Weapons within reach."""
        out, s = [], self.story
        if not s:
            return out
        for id, line in got.items():
            man, team = where[id]
            before, now, name = s["before"].get(id, {}), self.totals[id], self.name(man)
            for stats, what, marks in ((("rush_yards",), "rushing yards", (1000, 1500, 2000)), (("catch_yards",), "receiving yards", (1000, 1500, 2000)),
                                       (("pass_yards",), "passing yards", (2000, 3000, 4000, 5000)), (("sacks",), "sacks", (10, 15, 20)),
                                       (("rush_td", "catch_td"), "touchdowns", (10, 15, 20)), (("pass_td",), "touchdown passes", (20, 30, 40))):
                added = sum(line[k] for k in stats)
                total = sum(before.get(k, 0) + now[k] for k in stats)
                if added > 0 and not s["round"] and (passed := [m for m in marks if total - added < m <= total]):
                    out.append((self.say("season_yards" if what.endswith("yards") else "season_total", who=name, n=f"{passed[-1]:,}", what=what), BIG, team))
            for stat, what, least in (("rush_yards", "rushing yards", 120), ("catch_yards", "receiving yards", 130), ("pass_yards", "passing yards", 330)):
                best = max(least, s["bests"].get(stat, 0))
                if s["week"] >= 4 and line[stat] > 0 and now[stat] > best >= now[stat] - line[stat] and (id, stat) not in self.shown:
                    self.shown.add((id, stat))
                    out.append((self.say("season_best", what=what), BIG, team))
        if p.log:
            fresh: dict[int, Counter] = defaultdict(Counter)
            for team, spot, stat, amount in play_deeds(self.game, p):
                fresh[self.game.teams[team].roster[spot].id][stat] += amount
            for id in {*fresh, *got}:
                for weapon, what, value, mark in s["marks"].get(id, ()):
                    total = value + self._toward(weapon, self.deeds[id] + self.totals[id])
                    added = self._toward(weapon, fresh[id] + got.get(id, Counter()))
                    if added and total - added < mark <= total:
                        team = next(t for t in (0, 1) if any(m.id == id for m in self.game.teams[t].players))
                        out.insert(0, (self.say("mark", who=self.name(self.men[id]), weapon=weapon, n=f"{total:.0f}", what=what), HUGE, team))
        return out

    @staticmethod
    def _toward(weapon: str, line: Counter) -> float:
        from ..league.earning import FEATS          # the league is built on top of the game
        return FEATS[weapon].value(line)

    # --- while it runs ----------------------------------------------------

    def _during(self, p: PlayRecord, who) -> list[list]:
        """[second, words, size, team]"""
        out, log, b = [], p.log, p.before
        me, them = b.offense, b.defense
        missed: Counter = Counter()
        side = lambda id: me if log.sides.get(id) == "offense" else them
        scrimmage = p.kind in ("pass", "run", "two_point")
        Q = who("QB") if scrimmage else ""
        carrier, since, turned = None, 0.0, False
        for e in log.events:
            d, line = e.data, None
            id = d.get("player")
            if e.kind == "handoff":
                line, carrier, since = (self.say("handoff", who=who(id), way=WAYS.get(p.call, "")), CALM, me), id, e.time
            elif e.kind == "fake_handoff":
                line = self.say("fake"), CALM, me
            elif e.kind == "pressure":
                line = self.say("pressure", who=who(d["rusher"])), CALM, them
            elif e.kind == "scramble":
                line, carrier, since = (self.say("scramble", Q=Q), BIG, me), id, e.time
            elif e.kind == "throw":
                deep = d["x"] - b.ball_on >= 20
                line = self.say("throw_deep" if deep else "throw", Q=Q, who=who(d["target"])), BIG if deep else CALM, me
            elif e.kind == "catch":
                line, carrier, since = (self.say("catch_tight" if d["contested"] else "catch", who=who(id)), BIG if d["contested"] else CALM, me), id, e.time
            elif e.kind == "interception":
                line, carrier, turned = (self.say("picked", who=who(id)), HUGE, them), id, True
            elif e.kind in ("missed_tackle", "broken_tackle") and carrier:
                missed[d["carrier"]] += 1
                line = self.say("miss" if missed[d["carrier"]] == 1 else "miss_more", who=who(d["carrier"]), by=who(id)), \
                    CALM if missed[d["carrier"]] == 1 else BIG, side(d["carrier"])
            elif e.kind == "fumble":
                line, turned = (self.say("fumble"), HUGE, -1), True
            elif e.kind == "kick":
                kind = {"field_goal": "kick_up", "punt": "punt_up", "kickoff": "kickoff", "onside": "onside"}.get(d["type"])
                line = (self.say(kind, K=who(id)), BIG if kind == "onside" else CALM, me) if kind else None
            elif e.kind == "return":
                if d.get("how") != "interception" or p.kind not in ("pass", "run"):
                    line, carrier, turned = (self.say("return", who=who(id)), CALM, side(id)), id, True
                    out += self._running_back(p, e.time, who(id), side(id))
            elif e.kind == "kick_blocked":
                line = self.say("blocked"), HUGE, them
            elif e.kind == "muff":
                line = self.say("muff"), HUGE, -1
            elif e.kind == "weapon" and scrimmage:
                man = self.game.player(p, id)[2]
                if man.id not in self.shown or self.rng.random() < 0.12:
                    self.shown.add(man.id)
                    line = self.say("weapon", weapon=man.weapon), CALM, side(id)
            if line:
                out.append([round(e.time, 2), *line])
        if carrier and not turned and p.kind in ("pass", "run"):
            out += self._breaking_free(p, since, who(carrier), me)
        return out

    @staticmethod
    def _breaking_free_at(p, since: float, wanted) -> float | None:
        return next((f.time for f in p.log.frames if f.time > since and wanted(f.ball[0])), None)

    def _breaking_free(self, p, since: float, name: str, team: int) -> list[list]:
        """Said the moment he gets there, whether or not he goes all the way."""
        line, out = p.before.ball_on, []
        if (t := self._breaking_free_at(p, since, lambda x: x > line + 12)) is not None and line < 85:
            out.append([round(t, 2), self.say("loose", who=name), BIG, team])
        if (t := self._breaking_free_at(p, since, lambda x: x > line + 28)) is not None and line < 70:
            out.append([round(t, 2), self.say("gone", who=name), BIG, team])
        return out

    def _running_back(self, p, since: float, name: str, team: int) -> list[list]:
        """A kick return that gets past where most of them end."""
        far = (lambda x: x < 63) if team != p.before.offense else (lambda x: x > 37)
        t = self._breaking_free_at(p, since + 0.5, far) if p.kind in ("kickoff", "punt") else None
        start = next((f.ball[0] for f in p.log.frames if f.time >= since), 0)
        return [[round(t, 2), self.say("return_big", who=name), BIG, team]] if t is not None and abs(start - 63) > 18 else []

    # --- what it came to --------------------------------------------------

    def _result(self, p: PlayRecord, who) -> tuple:
        """(words, size, team)"""
        b, a, log, me, them = p.before, p.after, p.log, p.before.offense, p.before.defense
        T = self.names[me]
        if p.kind == "foul":
            return self.say("flag_pre", foul=self._foul(p), on=who(p.foul_on)), CALM, -1
        if p.kind == "kneel" or log is None:
            roster = self.game.teams[me].roster
            return self.say("knee", Q=self.name(roster["QB"])), CALM, me
        if p.kind in ("pass", "run") and nullified(p):
            return self.say("flag_back", foul=self._foul(p), on=who(p.foul_on)), BIG, -1
        for t in (0, 1):
            got = a.score[t] - b.score[t]
            if got == 6:
                return self._touchdown(p, who, t)
            if got == 2 and p.kind != "two_point":
                return self.say("safety", T=self.names[t]), HUGE, t
        return {"pass": self._scrimmage, "run": self._scrimmage}.get(p.kind, self._kick)(p, who)

    def _foul(self, p) -> str:
        return PENALTY.get(p.foul, p.foul.replace("_", " "))

    def _touchdown(self, p, who, team: int) -> tuple:
        T, log = self.names[team], p.log
        if team != p.before.offense or p.kind not in ("pass", "run"):
            man = next((e.data["player"] for e in reversed(log.events) if e.kind == "touchdown"), None)
            return self.say("td_other", T=T, who=who(man) if man else ""), HUGE, team
        what, yards = what_happened(p)
        yards = round(yards)
        catch = log.first("catch")
        man = who(catch.data["player"]) if catch else who("QB") if what == "scramble" else who("RB")
        if yards >= 30:
            return self.say("td_long", T=T, who=man, n=yards), HUGE, team
        return self.say("td_pass" if catch else "td_run", T=T, who=man, Q=who("QB")), HUGE, team

    def _scrimmage(self, p, who) -> tuple:
        b, a, log, me, them = p.before, p.after, p.log, p.before.offense, p.before.defense
        what, yards = what_happened(p)
        n = round(yards)
        gain = self.gain(n)
        stop = next((e for e in reversed(log.events) if e.kind in ("tackled", "sack")), None)
        by = who(stop.data.get("player") or stop.data.get("rusher")) if stop else ""
        size = lambda big: BIG if big else CALM
        words = {"n": abs(n) or "", "gain": gain, "by": by, "Q": who("QB")}
        if what == "interception":
            return self.say("pick_end", T=self.names[a.offense], spot=self.spot(a)), BIG, a.offense
        if log.first("fumble"):
            lost = len(log.possession_changes) % 2 == 1
            return self.say("lost" if lost else "kept", T=self.names[them if lost else me]), HUGE if lost else BIG, them if lost else me
        if what == "run":
            key = "run_loss" if n < 0 else "run_none" if n <= 2 else "run_some" if n <= 6 else "run_good" if n <= 14 else "run_big"
            return self.say(key, who=who("RB"), **words), size(n > 14), me if n > 2 else them
        if what == "scramble":
            return self.say("scrambled", **words | {"n": f"{n} yard{'s' if n != 1 else ''}" if n > 0 else ""}), size(n >= 10), me
        if what == "sack":
            return self.say("sack", **words), BIG, them
        if what == "complete":
            key = "pass_short" if n <= 3 else "pass_some" if n <= 9 else "pass_good" if n <= 19 else "pass_big"
            return self.say(key, who=who(log.first("catch").data["player"]), **words), size(n > 19), me
        target = log.first("throw")
        man = who(target.data["target"]) if target else ""
        for kind, key in (("batted", "batted"), ("broken_up", "broken"), ("drop", "dropped")):
            if e := log.first(kind):
                culprit = e.data["player"]
                if key == "broken" and log.sides.get(culprit) == "offense":
                    continue
                return self.say(key, by=who(culprit), who=who(culprit) if key == "dropped" else man), CALM, them
        if log.end_reason == "throw_away" or not man:
            return self.say("away", Q=who("QB")), CALM, them
        return self.say("off", who=man, Q=who("QB")), CALM, them

    def _kick(self, p, who) -> tuple:
        b, a, log, me = p.before, p.after, p.log, p.before.offense
        T, ends = self.names[me], log.end_reason
        if p.kind == "field_goal":
            if a.score[me] - b.score[me] == 3:
                return self.say("fg_good", K=who("K"), T=T), BIG, me
            missed = log.first("missed")
            why = {"short": "It was short.", "wide": "Wide."}.get(missed.data.get("why") if missed else "", "")
            return (self.say("fg_miss", K=who("K"), why=why or " ").strip(), BIG, a.offense) if not log.first("kick_blocked") else (self.say("blocked"), HUGE, 1 - me)
        if p.kind == "extra_point":
            good = a.score != b.score
            return self.say("xp_good" if good else "xp_miss", K=who("K")), CALM if good else BIG, me
        if p.kind == "two_point":
            good = a.score[me] != b.score[me]
            return self.say("two_good" if good else "two_bad", T=T), BIG, me if good else 1 - me
        kept = a.offense == me
        if p.kind == "onside":
            return self.say("onside_got" if kept else "onside_no", T=self.names[a.offense]), HUGE if kept else BIG, a.offense
        if ends == "touchback":
            return self.say("touchback"), CALM, a.offense
        if kept and p.kind == "punt" or kept and p.kind == "kickoff":
            return self.say("lost", T=T), HUGE, me
        if p.kind == "punt" and ends in ("fair_catch", "downed"):
            key = "pinned" if a.ball_on <= 12 else "fair" if ends == "fair_catch" else "downed"
            return self.say(key, T=self.names[a.offense], spot=self.spot(a)), CALM, a.offense
        man = next((e.data["player"] for e in log.events if e.kind == "return"), None)
        if man is None:
            return self.say("downed", spot=self.spot(a)), CALM, a.offense
        return self.say("returned_far" if a.ball_on >= 45 else "returned", who=who(man), spot=self.spot(a), to=self.spot(a).replace("at ", "to ", 1)), BIG if a.ball_on >= 45 else CALM, a.offense

    # --- what it means ----------------------------------------------------

    def _after(self, p: PlayRecord, who, last: bool) -> list[tuple]:
        """At most two, the most important ones."""
        b, a, me, them = p.before, p.after, p.before.offense, p.before.defense
        out: list[tuple] = []
        if p.log and p.kind in ("pass", "run") and not nullified(p):
            if p.foul and p.accepted:
                out.append((self.say("flag_add", foul=self._foul(p), on=who(p.foul_on)), BIG, -1))
            out += self._downs(p, me, them)
        out += self._scoring(p)
        if not nullified(p):
            numbers = self._numbers(p)
            # A thousand yards is worth more than a first down. Points still come before both.
            out = sorted(numbers + out, key=lambda line: -line[1]) if self._quiet(p) else out + numbers
        if p.kind == "punt" and self.punts[me] + 1 >= 3:
            n = self.punts[me] + 1
            out.append((self.say("punts", n=WORDS.get(n, n), N=WORDS.get(n, str(n)).capitalize(), T=self.names[me]), CALM, me))
        out = out[:1 if self._quiet(p) else 2]
        if last or a.phase == "over":
            tie = a.score[0] == a.score[1]
            won = 0 if a.score[0] > a.score[1] else 1
            now = self._what_now(a) if last or a.phase == "over" else []
            key = "over_tie" if tie else "over_ot" if b.quarter == 5 else "over_close" if abs(a.score[0] - a.score[1]) <= 8 else "over"
            return out[:1] + [(self.say(key, T=self.names[won], score=self.score(a), tie=a.score[0]), HUGE, -1 if tie else won)] + now
        if a.quarter != b.quarter:
            out = out[:1] + [self._quarter_over(a)]
        return out

    def _quarter_over(self, s) -> tuple:
        """`s` is the start of the new one."""
        line = self.say("to_ot") if s.quarter == 5 else self.say("half", score=self.full_score(s)) if s.quarter == 3 else \
            self.say("quarter", nth={2: "first", 4: "third"}.get(s.quarter, ""), score=self.full_score(s))
        return line, HUGE if s.quarter == 5 else BIG, -1

    def _quiet(self, p) -> bool:
        return p.before.score == p.after.score

    def _downs(self, p, me: int, them: int) -> list[tuple]:
        b, a = p.before, p.after
        if a.score != b.score or len(p.log.possession_changes) % 2:
            return []
        made = a.offense == me and a.phase == "play" and a.down == 1 and what_happened(p)[1] >= b.distance - 0.05
        T, O = self.names[me], self.names[them]
        if b.down == 4:
            return [(self.say("fourth_made", T=T), BIG, me)] if made else [(self.say("fourth_failed", O=O), HUGE, them)] if a.offense == them else []
        if b.down == 3:
            return [(self.say("third_made", T=T), BIG, me)] if made else [(self.say("third_failed"), CALM, them)] if a.offense == me and a.down == 4 else []
        return [(self.say("first"), CALM, me)] if made and self.rng.random() < 0.5 else []

    def _scoring(self, p) -> list[tuple]:
        b, a = p.before, p.after
        if a.score == b.score or p.kind == "extra_point":
            return []
        t = 0 if a.score[0] - b.score[0] > a.score[1] - b.score[1] else 1
        T, mine, theirs, was = self.names[t], a.score[t], a.score[1 - t], b.score[t] - b.score[1 - t]
        if mine == theirs:
            out = [(self.say("level", tie=mine), BIG, t)]
        elif mine > theirs:
            out = [(self.say("lead_new" if was <= 0 else "lead_more", T=T, score=self.score(a)), BIG if was <= 0 else CALM, t)]
        else:
            out = [(self.say("closer", T=T, score=self.score(a)), CALM, t)]
        run = self.run[1] + mine - b.score[t] if self.run[0] == t else 0
        if run >= 13:
            out.append((self.say("streak", n=run, T=T), BIG, t))
        return out

    def _numbers(self, p) -> list[tuple]:
        """Milestones, on the play that reaches them."""
        out = []
        got: dict[int, Counter] = defaultdict(Counter)
        where = {}
        for team, spot, stat, amount in credits(self.game, p):
            man = self.game.teams[team].roster[spot]
            got[man.id][stat] += amount
            where[man.id] = man, team
        season = self._season_numbers(p, got, where)
        for id, line in got.items():
            man, team = where[id]
            now, name = self.totals[id], self.name(man)
            for stats, key in ((("rush_td", "catch_td"), "td_more"), (("sacks",), "sack_more"), (("interceptions",), "pick_more")):
                n = round(sum(now[s] for s in stats))
                if any(line[s] for s in stats) and n >= 2:
                    out.insert(0, (self.say(key, who=name, nth=NTH.get(n, f"{n}th"), n=WORDS.get(n, n)), BIG, team))
            for stat, key, marks in (("rush_yards", "run_total", (75, 100, 150, 200, 250)), ("catch_yards", "catch_total", (100, 150, 200, 250)),
                                     ("pass_yards", "pass_total", (250, 300, 400, 500))):
                n = round(now[stat])
                if line[stat] and any(n - line[stat] < m <= n for m in marks):
                    out.append((self.say(key, who=name, n=n), CALM, team))
        return season + out
