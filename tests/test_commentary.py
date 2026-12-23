"""The commentator: always something true to say, never anything early, and never the same phrase over and over."""
import re
from dataclasses import replace

import pytest

from footballsim.game.box_score import nullified, tally
from footballsim.game.commentary import BIG, HUGE, LEAD, SAY, Commentator, pack_commentary
from footballsim.game.simulator import Game, GameSimulator
from footballsim.game_viewer import pack_game
from footballsim.league.league import new_league


@pytest.fixture(scope="module")
def games():
    teams = list(new_league(24).teams.values())
    return [GameSimulator(teams[s], teams[s + 9], s, keep_frames=True).play_game() for s in range(6)]


@pytest.fixture(scope="module")
def called(games):
    return [pack_commentary(g) for g in games]


def test_every_play_is_called_in_order_and_ends_with_what_happened(games, called):
    for game, talk in zip(games, called):
        assert len(talk) == len(game.plays)
        for p, c in zip(game.plays, talk):
            times = [line[0] for line in c["lines"]]
            assert times == sorted(times) and len(set(times)) == len(times)
            assert (times[0] < 0) == (c["lead"] > 0) and (not c["lead"] or times[0] == -c["lead"]) and c["lead"] in (0, LEAD, 2 * LEAD)
            end = (len(p.log.frames) - 1) * 0.1 if p.log else 0
            if p.log and p.log.end_reason == "throw_away":
                end = p.log.end_time        # the rest of the film only shows where the ball went
            assert sum(t >= end - 0.11 for t in times) >= 1 and times[-1] <= end + c["hold"]
            for t, text, size, team in c["lines"]:
                assert text and text[0] == text[0].upper() and text[-1] in ".!" and size in (0, 1, 2) and team in (-1, 0, 1)
                assert "{" not in text and "  " not in text and "None" not in text and not re.search(r"[.!?] [a-z]", text), text


def test_the_commentator_cannot_see_ahead(games, called):
    """With the rest of the game missing, everything said up to then is the same, except that it seems to be the end."""
    for game, talk in zip(games[:3], called):
        for stop in (20, 77, len(game.plays) - 3):
            short = Game(game.teams, game.plays[:stop], replace(game.final, score=(99, 0)))
            assert pack_commentary(short)[:stop - 1] == talk[:stop - 1]


def test_nothing_is_said_before_it_happens(games):
    """Cut the log off at the moment of each line. Whatever was said until then was already known."""
    game = games[0]
    for i, p in enumerate(game.plays[:70]):
        if not p.log or p.kind not in ("pass", "run"):
            continue
        teller = Commentator(game)
        teller.started = True
        who = lambda id: teller.name(game.player(p, id)[2])
        lines = teller._during(p, who)
        for t in {line[0] for line in lines}:
            log = replace(p.log, events=[e for e in p.log.events if e.time <= t + 1e-6], frames=[f for f in p.log.frames if f.time <= t + 0.01],
                          end_reason=None)
            again = Commentator(game)._during(replace(p, log=log, after=p.before), who)
            assert {x[0] for x in again if x[0] <= t} == {x[0] for x in lines if x[0] <= t}


def test_scores_and_turnovers_are_big_moments(games, called):
    for game, talk in zip(games, called):
        for p, c in zip(game.plays, talk):
            text = " ".join(line[1] for line in c["lines"])
            for team in (0, 1):
                if p.after.score[team] - p.before.score[team] == 6:
                    assert teller_name(game, team) in text and any(line[2] == HUGE for line in c["lines"])
                    assert "ouchdown" in text or "score" in text
            if p.log and p.kind == "pass" and p.log.first("interception") and not nullified(p):
                assert any(line[2] == HUGE for line in c["lines"])


def teller_name(game, team):
    return Commentator(game).names[team]


def test_the_numbers_are_right(games, called):
    """What he says about the score at the end of each quarter and of the game."""
    for game, talk in zip(games, called):
        last = " ".join(line[1] for line in talk[-1]["lines"])
        a, b = sorted(game.final.score, reverse=True)
        assert f"{a}–{b}" in last or a == b and "tie" in last
        whole = " ".join(line[1] for c in talk for line in c["lines"])
        first = next(p for p in game.plays if p.before.quarter == 3)
        half = re.search(r"halftime\. ([^.]*)\.", whole)[1]
        assert all(str(n) in half for n in first.before.score)
        assert whole.count("halftime") == whole.count("the end of the first") == whole.count("the end of the third") == 1
        for p, c in zip(game.plays, talk):
            for _, words, *_ in c["lines"]:
                if m := re.search(r"takes the lead, (\d+)–(\d+)", words):
                    assert sorted(p.after.score, reverse=True) == [int(m[1]), int(m[2])]
        assert tally(game)


def test_he_does_not_repeat_himself(called):
    for talk in called:
        said = [line[1] for c in talk for line in c["lines"]]
        assert len(set(said)) > 0.55 * len(said)
        assert max(sum(a == b for a, b in zip(said, said[k:])) for k in (1, 2)) < 0.05 * len(said)


def test_a_game_keeps_a_good_pace(games, called):
    for game, talk in zip(games, called):
        extra = sum(c["lead"] + c["hold"] - 1.8 for c in talk)
        assert extra < 5 * 60
        assert 0.15 < sum(c["lead"] > 0 for c in talk) / len(talk) < 0.6


def test_the_same_game_is_called_the_same_way_and_the_page_has_it(games, called):
    assert pack_commentary(games[0]) == called[0]
    assert [p["talk"] for p in pack_game(games[0])["plays"]] == called[0]
    assert all(len(v) >= 1 for v in SAY.values()) and BIG < HUGE


# --- what he knows about the season ---------------------------------------

ME = "Brewmasters"


@pytest.fixture(scope="module")
def season(tmp_path_factory):
    """Ten weeks of made-up results, in which one back runs wild and Milwaukee keeps winning."""
    from footballsim.league.season import GameResult
    league = new_league(3)
    league.pick(ME)
    s = league.start_season()
    star = league.teams[ME].roster["RB"]
    for week in range(1, 11):
        out = []
        for f in s.fixtures(week):
            a, b = (30, 10) if f.home == ME else (10, 30) if f.away == ME else (20 + week % 3, 17)
            stats = {star.id: {"rush_yards": 105, "rush_td": 1, "powered": 7, "carries": 20}} if ME in (f.home, f.away) else {league.teams[f.home].roster["MLB"].id: {"stuffs": 1, "tackles": 5}}
            out.append(GameResult(week, f.home, f.away, a, b, False, 1, "", stats))
        s.add(out, league.places)
    return league, star


def test_the_briefing_is_right_and_knows_no_later_week(season):
    from footballsim.league.briefing import brief
    league, star = season
    f = next(f for f in league.season.fixtures(11) if ME in (f.home, f.away)) if any(ME in (f.home, f.away) for f in league.season.fixtures(11)) \
        else next(f for f in league.season.fixtures(12) if ME in (f.home, f.away))
    home, away = league.teams[f.home], league.teams[f.away]
    side = 0 if f.home == ME else 1
    now = brief(league, 11, home, away)
    mine = now["teams"][side]
    games = sum(ME in (r.home, r.away) for r in league.season.results)
    assert (mine["wins"], mine["losses"], mine["streak"]) == (games, 0, f"W{games}") and mine["place"] == 1
    assert now["before"][star.id]["rush_yards"] == 105 * games
    kinds = {n[2]: n[0] for n in now["notes"]}
    assert kinds[star.id] in ("leads", "form", "chase")
    early = brief(league, 4, home, away)
    assert early["teams"][side]["wins"] <= 3 and early["before"][star.id]["rush_yards"] <= 315
    first = brief(league, 1, home, away)
    assert first["teams"][0]["games"] == 0 and not first["notes"] and not first["before"]


def test_he_talks_about_the_season_and_only_then(season, games):
    from footballsim.league.briefing import brief
    league, star = season
    other = next(t for t in league.teams if t != ME)
    game = GameSimulator(league.teams[ME], league.teams[other], 5).play_game()
    story = brief(league, 11, league.teams[ME], league.teams[other])
    talk = pack_commentary(game, story)
    said = [line[1] for c in talk for line in c["lines"]]
    whole = " ".join(said)
    assert "week 11" in whole.lower() and "Milwaukee" in talk[0]["lines"][0][1] and "in a row" in whole or "straight win" in whole
    assert re.search(r"–\d+", " ".join(line[1] for line in talk[-1]["lines"]))
    assert not any("{" in s or "None" in s or re.search(r"[.!?] [a-z]", s) for s in said)
    # The same game without a season is called as before, and nothing about the year slips in.
    plain = " ".join(line[1] for c in pack_commentary(game) for line in c["lines"])
    assert "season" not in plain and "straight win" not in plain
    longer = sum(c["lead"] + c["hold"] for c in talk) - sum(c["lead"] + c["hold"] for c in pack_commentary(game))
    assert longer < 75


def test_big_season_moments_come_on_the_play_that_makes_them(season):
    from footballsim.league.briefing import brief
    league, star = season
    other = next(t for t in league.teams if t != ME)
    game = GameSimulator(league.teams[ME], league.teams[other], 6).play_game()
    runs = [(i, what_yards(p)) for i, p in enumerate(game.plays) if p.kind == "run" and p.names.get("RB", "RB") == "RB" and p.before.offense == 0 and p.log and not nullified(p)]
    story = brief(league, 11, league.teams[ME], league.teams[other])
    total, at = 0, None
    for i, yards in runs:
        if total < 20 <= total + yards and at is None:
            at = i
        total += yards
    story["before"][star.id] = {"rush_yards": 980}
    talk = pack_commentary(game, story)
    where = [i for i, c in enumerate(talk) if any("1,000 rushing yards" in line[1] for line in c["lines"])]
    assert where == ([at] if at is not None else [])


def what_yards(p):
    from footballsim.game.box_score import what_happened
    return round(what_happened(p)[1])


@pytest.mark.parametrize("round, winner, loser", [("Divisional", "Conference Championship", "season is over"), ("League Championship", "", "")])
def test_what_a_playoff_game_means(season, round, winner, loser):
    from footballsim.league.briefing import brief
    league, _ = season
    a, b = league.teams[ME], league.teams["Gale"]
    game = GameSimulator(a, b, 9, must_win=True).play_game()
    talk = pack_commentary(game, brief(league, 20, a, b, round))
    end = " ".join(line[1] for line in talk[-1]["lines"])
    assert winner in end and loser in end and ("champion" in end or "title" in end) == (round == "League Championship")
    assert round in talk[0]["lines"][0][1]


def test_a_ball_thrown_away_is_seen_leaving_and_changes_nothing(games):
    """The film goes on after the play is over: out of his hand, and over the sideline."""
    from footballsim.engine.geometry import FIELD_WIDTH
    away = [(g, i, p) for g in games for i, p in enumerate(g.plays) if p.log and p.log.end_reason == "throw_away"]
    assert away
    for g, i, p in away:
        log = p.log
        held = next(f for f in log.frames if abs(f.time - log.end_time) < 0.01)
        after = [f for f in log.frames if f.time > log.end_time + 0.01]
        assert len(after) >= 5 and max(f.ball[2] for f in after) > 2.0 and after[-1].ball[2] < 0.5
        assert not 0 <= after[-1].ball[1] <= FIELD_WIDTH and after[-1].ball[0] > p.before.ball_on
        assert held.players["QB"][:2] == pytest.approx(held.ball[:2], abs=0.05)
        # Nobody jumps, and the clock and the down only know about the play itself.
        for a, b in zip(log.frames, log.frames[1:]):
            assert all(abs(a.players[k][0] - b.players[k][0]) < 1.5 and abs(a.players[k][1] - b.players[k][1]) < 1.5 for k in a.players)
        assert max(e.time for e in log.events) <= log.end_time + 0.01
        # He says so when the ball leaves, not when it lands.
        said = pack_commentary(g)[i]
        assert any(abs(line[0] - log.end_time) < 0.11 for line in said["lines"]) and said["hold"] >= 0.6
