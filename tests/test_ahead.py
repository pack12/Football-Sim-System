"""Watching at once: your game comes first, is often made early, and is never a different game because of that."""
import copy
import threading
import time
from functools import partial

import pytest

from footballsim.app import game as app_game
from footballsim.app.ahead import Ahead, mark_of
from footballsim.app.game import Busy, Game
from footballsim.league.league import League, new_league
from footballsim.league.matches import play_week
from footballsim.league.office import Office
from footballsim.league.season import GameResult
from footballsim.league.talent import group_of, overall
from footballsim.league.turns import own_job, play_a_week
from test_app import quick

ME = "Harbormen"


@pytest.fixture
def league():
    made = new_league(3)
    made.pick(ME)
    made.start_season()
    return made


def fake(job):
    fixture, home, away, seed, page, story = job
    page.write_text(f"{fixture.home} {fixture.week}")
    return GameResult(fixture.week, fixture.home, fixture.away, 20, 17, False, seed, fixture.round)


def until(what, seconds=10):
    end = time.time() + seconds
    while not what() and time.time() < end:
        time.sleep(0.01)
    assert what()


# --- the helper -----------------------------------------------------------

def test_the_mark_follows_everything_that_matters(league, tmp_path):
    mark = mark_of(own_job(league))
    assert mark == mark_of(own_job(league))
    league.save(tmp_path / "l.json")
    assert mark_of(own_job(League.load(tmp_path / "l.json"))) == mark       # the same after a restart
    Office(league).cut(ME, league.teams[ME].players[-1])
    assert mark_of(own_job(league)) != mark


def test_a_prepared_game_is_taken_once(league, tmp_path):
    made = []
    ahead = Ahead(tmp_path, lambda job: made.append(1) or fake(job))
    job = own_job(league)
    ahead.prepare(job)
    until(lambda: ahead.ready(job))
    ahead.prepare(job)
    result, page = ahead.take(job)
    assert len(made) == 1 and page.exists() and result.home_score == 20 and not ahead.ready(job)


def test_the_newest_wish_wins(league, tmp_path):
    go = threading.Event()
    ahead = Ahead(tmp_path, lambda job: go.wait(5) and fake(job))
    old = copy.deepcopy(own_job(league))        # the game never changes a team that a job is about
    ahead.prepare(old)
    Office(league).cut(ME, league.teams[ME].players[-1])
    new = own_job(league)
    ahead.prepare(new)
    go.set()
    until(lambda: ahead.ready(new))
    assert not ahead.ready(old) and len(list(tmp_path.glob("ahead-*.html"))) == 1


def test_a_failure_ahead_of_time_is_only_told_when_it_matters(league, tmp_path):
    def broken(job):
        raise RuntimeError("oh no")
    ahead = Ahead(tmp_path, broken)
    ahead.prepare(own_job(league))
    until(lambda: ahead.working is None)
    with pytest.raises(RuntimeError, match="oh no"):
        ahead.take(own_job(league))


# --- in the game ----------------------------------------------------------

def slow_rest(gate, teams, fixtures, seed, year, watch, page, progress=None, story=None, ready=None):
    gate.wait(10)
    out = quick(teams, fixtures, seed, year, watch, page, progress)
    return [ready if ready and r.home == ready.home else r for r in out]


@pytest.fixture
def game(league, tmp_path, monkeypatch):
    gate = threading.Event()
    monkeypatch.setattr(app_game, "play_a_week", partial(play_a_week, play=partial(slow_rest, gate)))
    league.save(tmp_path / "league.json")
    made = Game(tmp_path / "league.json")
    made.ahead.run, made.gate = fake, gate
    yield made
    gate.set()
    made.wait()


def test_your_game_can_be_watched_while_the_others_are_played(game):
    before = game.file.read_text()
    game.watch_now()
    until(lambda: game.job and game.job.get("ready") == 1)
    assert ME in str([game.league.season.fixtures(1)]) and game.watch(1).read_text().endswith(" 1")
    assert game.file.read_text() == before and game.state()["home"]["phase"] == "ready"     # nothing is given away or saved yet
    with pytest.raises(Busy):
        game.pick("Tides")
    game.gate.set()
    game.wait()
    state = game.state()
    assert state["home"]["phase"] == "unseen" and not state["report"].get("error") and state["report"]["yours"]
    r = next(r for r in game.league.season.results if ME in (r.home, r.away))
    assert (r.home_score, r.away_score) == (20, 17) and len(game.league.season.results) == 16
    assert League.load(game.file).season.week == 2


def test_the_next_game_is_made_while_you_look_around_and_again_after_a_cut(game):
    game.gate.set()
    game.eager = True
    game.state()
    until(lambda: game.ahead.have)
    first = game.ahead.have[0]
    game.state()
    assert game.ahead.count == 1        # looking again changes nothing
    worst = min((p for p in game.league.teams[ME].players if group_of(p) == "WR"), key=overall).id
    game.cut(worst)
    until(lambda: game.ahead.have and game.ahead.have[0] != first)
    game.play()             # also used when he skips to the result
    game.wait()
    assert next(r for r in game.league.season.results if ME in (r.home, r.away)).home_score == 20


def test_nothing_is_made_when_there_is_nothing_to_play(game):
    game.eager = True
    league = League.load(game.file)
    Office(league).cut(ME, league.teams[ME].roster["K"])
    league.save(game.file)
    game.state()
    time.sleep(0.3)
    assert game.ahead.have is None and game.ahead.working is None


def test_a_week_off_is_just_played(game):
    game.gate.set()
    while any(ME in (f.home, f.away) for f in game.league.season.fixtures(game.league.season.week)):
        game.watch_now()
        game.wait()
        assert not game.report.get("error"), game.report
    game.watch_now()
    game.wait()
    assert game.report["yours"] is False and game.state()["home"]["phase"] == "ready"


def test_it_really_is_the_same_game(tmp_path):
    """For real: made ahead, the result and the page are those of an ordinary week."""
    league = new_league(3)
    league.pick(ME)
    season = league.start_season()
    job = own_job(league)
    ahead = Ahead(tmp_path)
    result, page = ahead.take(job)
    ahead.close()
    fixture = [f for f in season.fixtures(1) if ME in (f.home, f.away)]
    i = season.fixtures(1).index(fixture[0])
    two = season.fixtures(1)[:i + 1][-2:] if i else season.fixtures(1)[:1]
    from footballsim.league.matches import _play, make_job
    usual = _play(make_job(league.teams, season.fixtures(1), i, league.seed, league.year, tmp_path / "usual.html", job[5]))
    assert usual == result and (tmp_path / "usual.html").read_bytes() == page.read_bytes()
    # And a week takes it as it is, without playing it twice.
    done = []
    out = play_week(league.teams, two if fixture[0] in two else fixture, league.seed, league.year, ME, None, lambda n, total: done.append((n, total)), ready=result)
    assert result in out and all(n > 1 for n, _ in done)
