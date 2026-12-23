"""Play-by-play lines and statistics, read from the logs only."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .rules import read_ending
from .simulator import Game, PlayRecord
from .state import GameState

ORDINAL = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th"}


@dataclass
class TeamStats:
    plays: int = 0
    rushes: int = 0
    rush_yards: float = 0
    attempts: int = 0
    completions: int = 0
    pass_yards: float = 0
    pass_touchdowns: int = 0
    rush_touchdowns: int = 0
    interceptions: int = 0
    fumbles_lost: int = 0
    sacks: int = 0              # taken
    sack_yards: float = 0
    first_downs: int = 0
    third_downs: int = 0
    third_downs_made: int = 0
    fourth_downs: int = 0
    fourth_downs_made: int = 0
    penalties: int = 0
    penalty_yards: float = 0
    punts: int = 0
    field_goals: int = 0
    field_goals_made: int = 0
    drives: int = 0
    seconds: float = 0
    receiving: dict[str, list[float]] = field(default_factory=lambda: defaultdict(lambda: [0, 0, 0]))
    foul_kinds: Counter = field(default_factory=Counter)

    @property
    def yards(self) -> float:
        return self.rush_yards + self.pass_yards - self.sack_yards


def what_happened(p: PlayRecord) -> tuple[str, float]:
    """(run, complete, incomplete, interception, sack or scramble; yards) for a play from scrimmage."""
    log, line = p.log, p.before.ball_on
    change = log.possession_changes[0] if log.possession_changes else None
    spot = change.x if change else read_ending(log).spot
    gained = min(spot, 100.0) - line
    if p.kind == "run":
        return "run", gained
    caught = log.first("catch")
    if caught:
        return "complete", gained
    if log.first("interception"):
        return "interception", 0.0
    if log.first("scramble") and log.end_reason != "sack":
        return "scramble", gained
    if log.end_reason in ("incomplete", "throw_away"):
        return "incomplete", 0.0
    return "sack", min(gained, 0.0)


def nullified(p: PlayRecord) -> bool:
    """An accepted penalty usually wipes out the play. A personal foul is added to it."""
    return p.accepted and p.foul not in ("face_mask", "roughing_passer", "unnecessary_roughness") and not (
        p.log and p.log.possession_changes)


def tally(game: Game) -> tuple[TeamStats, TeamStats]:
    stats = (TeamStats(), TeamStats())
    last_drive = None
    for previous, p in zip([None, *game.plays], game.plays):
        b, a, mine = p.before, p.after, stats[p.before.offense]
        if p.foul and p.accepted:
            on = b.offense if p.kind == "foul" and p.foul != "offside" or p.log and \
                p.log.sides[p.foul_on] == "offense" else b.defense
            stats[on].penalties += 1
            stats[on].foul_kinds[p.foul] += 1
            if a.offense == b.offense:
                stats[on].penalty_yards += abs(a.ball_on - b.ball_on)
        if b.phase != "play":
            last_drive = None
            continue
        if last_drive != b.offense:
            mine.drives += 1
            last_drive = b.offense
        # The wait before this snap counts too, when the clock was running.
        if previous and previous.after.quarter == b.quarter and previous.after.offense == b.offense:
            mine.seconds += previous.after.clock - b.clock
        mine.seconds += b.clock - a.clock if a.quarter == b.quarter else b.clock
        if p.kind == "punt":
            mine.punts += 1
        if p.kind == "field_goal" and p.log:
            mine.field_goals += 1
            mine.field_goals_made += p.log.end_reason == "field_goal"
        if p.kind not in ("pass", "run") or nullified(p):
            continue
        what, yards = what_happened(p)
        touchdown = a.score[b.offense] - b.score[b.offense] == 6
        mine.plays += 1
        if what in ("run", "scramble"):
            mine.rushes += 1
            mine.rush_yards += yards
            mine.rush_touchdowns += touchdown
        elif what == "sack":
            mine.sacks += 1
            mine.sack_yards -= yards
        else:
            mine.attempts += 1
            if what == "complete":
                mine.completions += 1
                mine.pass_yards += yards
                mine.pass_touchdowns += touchdown
                man = mine.receiving[p.log.first("catch").data["player"]]
                man[0] += 1
                man[1] += yards
                man[2] += touchdown
            mine.interceptions += what == "interception"
        lost = len(p.log.possession_changes) % 2 == 1
        mine.fumbles_lost += lost and what != "interception"
        made = not lost and (yards >= b.distance or touchdown)
        mine.first_downs += made
        if b.down == 3:
            mine.third_downs += 1
            mine.third_downs_made += made
        if b.down == 4:
            mine.fourth_downs += 1
            mine.fourth_downs_made += made
    return stats


def spot_name(s: GameState, names: tuple[str, str], team: int, ball_on: float) -> str:
    if round(ball_on) == 50:
        return "midfield"
    own = ball_on < 50
    return f"{names[team if own else 1 - team]} {max(1, round(ball_on if own else 100 - ball_on))}"


def situation(s: GameState, names: tuple[str, str]) -> str:
    """Such as "3rd and 6 at Home 34". Empty for kickoffs and tries."""
    if s.phase != "play":
        return ""
    goal = s.distance >= 100 - s.ball_on - 0.5
    return f"{ORDINAL[s.down]} and {'goal' if goal else max(1, round(s.distance))} at {spot_name(s, names, s.offense, s.ball_on)}"


def outcome(p: PlayRecord, names: tuple[str, str], who=lambda play_id: play_id) -> str:
    """What happened, without the clock, the situation or the score. `who` names a player in the play."""
    b, a = p.before, p.after
    them = names[b.defense]
    text = p.kind.replace("_", " ")
    ends = p.log.end_reason if p.log else ""
    if p.kind == "foul":
        text = f"{p.foul.replace('_', ' ')} on {who(p.foul_on)}"
    elif p.kind in ("pass", "run"):
        what, yards = what_happened(p)
        gain = f"{abs(round(yards))} yard{'s' if abs(round(yards)) != 1 else ''}"
        gain = f"loses {gain}" if round(yards) < 0 else "no gain" if round(yards) == 0 else gain
        target = p.log.first("throw")
        text = {"run": f"{who('RB')} runs {p.call.replace('_', ' ')}, {gain}", "scramble": f"{who('QB')} scrambles, {gain}",
                "sack": f"{who('QB')} sacked, {gain}", "interception": f"{who('QB')} intercepted by {who(p.log.first('interception').data['player'])}" if p.log.first("interception") else "",
                "incomplete": f"{who('QB')} incomplete{' to ' + who(target.data['target']) if target else ', thrown away'}",
                "complete": f"{who('QB')} to {who(p.log.first('catch').data['player']) if p.log.first('catch') else ''}, {gain}"}[what]
        if len(p.log.possession_changes) % 2 and what != "interception":
            text += f", fumble recovered by {them}"
    elif p.kind in ("kickoff", "onside"):
        text = "onside kick" if p.kind == "onside" else "kickoff"
        if a.phase == "play":
            how = "touchback" if ends == "touchback" else "recovered by " + names[a.offense] if p.kind == "onside" \
                or a.offense == b.offense else "short" if ends in ("short_kick", "kick_out") else "returned"
            text += f", {how}{' to' if how == 'returned' else ','} {spot_name(a, names, a.offense, a.ball_on)}"
    elif p.kind == "punt":
        text = f"punt, {ends.replace('_', ' ')}" if ends in ("fair_catch", "downed", "touchback") else "punt"
        if p.log.first("kick_blocked"):
            text = "punt blocked"
        elif p.log.first("muff"):
            text = f"punt, dropped by {who(p.log.first('muff').data['player'])} and recovered by {names[a.offense]}"
    elif p.kind == "field_goal":
        text = f"{round(117 - b.ball_on)} yard field goal {'good' if ends == 'field_goal' else 'blocked' if p.log.first('kick_blocked') else 'missed'}"
    elif p.kind == "extra_point":
        text = "extra point " + ("good" if a.score != b.score else "no good")
    elif p.kind == "two_point":
        text = "two point try " + ("good" if a.score[b.offense] != b.score[b.offense] else "fails")
    for team in (0, 1):
        if a.score[team] - b.score[team] == 6:
            text += f". Touchdown {names[team]}"
        elif a.score[team] - b.score[team] == 2 and p.kind != "two_point":
            text += f". Safety, {names[team]}"
    if p.foul and p.kind != "foul":
        text += f" ({p.foul.replace('_', ' ')} on {who(p.foul_on)}, {'accepted' if p.accepted else 'declined'})"
    if p.timeout is not None:
        text += f" [timeout {names[p.timeout]}]"
    return text


def describe(p: PlayRecord, names: tuple[str, str], who=lambda play_id: play_id) -> str:
    """One line of play-by-play."""
    b, a = p.before, p.after
    clock = f"{'OT' if b.quarter == 5 else f'Q{b.quarter}'} {int(b.clock) // 60}:{int(b.clock) % 60:02d}"
    where, text = situation(b, names), outcome(p, names, who)
    score = f"{names[0]} {a.score[0]}, {names[1]} {a.score[1]}" if a.score != b.score else ""
    return f"{clock}  {names[b.offense]}: {where + ', ' if where else ''}{text}{'. ' + score if score else ''}"


def stat_rows(home: TeamStats, away: TeamStats) -> list[tuple[str, str, str]]:
    clock = lambda s: f"{int(s.seconds) // 60}:{int(s.seconds) % 60:02d}"
    rows = [
        ("Total yards", lambda s: f"{s.yards:.0f}"), ("Plays", lambda s: s.plays),
        ("First downs", lambda s: s.first_downs),
        ("Passing", lambda s: f"{s.completions}/{s.attempts}, {s.pass_yards:.0f} yds, {s.pass_touchdowns} TD, {s.interceptions} INT"),
        ("Rushing", lambda s: f"{s.rushes}, {s.rush_yards:.0f} yds, {s.rush_touchdowns} TD"),
        ("Sacked", lambda s: f"{s.sacks} for {s.sack_yards:.0f}"),
        ("Third downs", lambda s: f"{s.third_downs_made}/{s.third_downs}"),
        ("Fourth downs", lambda s: f"{s.fourth_downs_made}/{s.fourth_downs}"),
        ("Turnovers", lambda s: s.interceptions + s.fumbles_lost), ("Punts", lambda s: s.punts),
        ("Field goals", lambda s: f"{s.field_goals_made}/{s.field_goals}"),
        ("Penalties", lambda s: f"{s.penalties} for {s.penalty_yards:.0f}"), ("Possession", clock)]
    return [(label, str(f(home)), str(f(away))) for label, f in rows]


def box_score(game: Game) -> str:
    names = tuple(t.name for t in game.teams)
    out = [f"{names[0]} {game.final.score[0]}, {names[1]} {game.final.score[1]}"
           + (" (overtime)" if game.final.quarter == 5 else ""), "",
           f"{'':<14}{names[0]:>32}{names[1]:>32}"]
    out += [f"{label:<14}{home:>32}{away:>32}" for label, home, away in stat_rows(*tally(game))]
    return "\n".join(out)


# --- players --------------------------------------------------------------

def credits(game: Game, p: PlayRecord) -> list[tuple[int, str, str, float]]:
    """(team, depth chart spot, statistic, amount) for everyone who earned something on a play."""
    out: list[tuple[int, str, str, float]] = []
    if not p.log or p.kind not in ("pass", "run", "field_goal", "extra_point") or nullified(p):
        return out

    def give(play_id: str, **stats: float) -> None:
        team, spot, _ = game.player(p, play_id)
        out.extend((team, spot, k, v) for k, v in stats.items() if v)

    log, b, a = p.log, p.before, p.after
    scored = a.score[b.offense] - b.score[b.offense]
    if p.kind in ("field_goal", "extra_point"):
        give("K", **({"fg_tried": 1, "fg_made": scored == 3} if p.kind == "field_goal" else {"xp_made": scored == 1}))
        return out
    what, yards = what_happened(p)
    yards = round(yards)
    if what in ("run", "scramble"):
        give("RB" if what == "run" else "QB", carries=1, rush_yards=yards, rush_td=scored == 6)
    elif what == "sack":
        give("QB", sacked=1)
    else:
        give("QB", attempts=1, completions=what == "complete", pass_yards=yards if what == "complete" else 0,
             pass_td=what == "complete" and scored == 6, thrown_away=what == "interception")
        if throw := log.first("throw"):
            give(throw.data["target"], targets=1)
        if what == "complete":
            give(log.first("catch").data["player"], catches=1, catch_yards=yards, catch_td=scored == 6)
        if what == "interception":
            give(log.first("interception").data["player"], interceptions=1)
    if what == "sack" and not log.first("sack") and (loose := log.first("fumble")):
        give(loose.data["by"], sacks=1)         # he knocked it out before the quarterback was down
    for e in log.events:
        if e.kind == "tackled":
            give(e.data["player"], tackles=1)
        elif e.kind == "sack":
            give(e.data["rusher"], tackles=1, sacks=1)
        elif e.kind == "broken_up":
            team, _, _ = game.player(p, e.data["player"])
            if team == b.defense:
                give(e.data["player"], broken_up=1)
    return out


def player_stats(game: Game) -> dict[tuple[int, str], Counter]:
    """(team, spot) -> totals for the game."""
    out: dict[tuple[int, str], Counter] = defaultdict(Counter)
    for p in game.plays:
        for team, spot, stat, amount in credits(game, p):
            out[team, spot][stat] += amount
    return out
