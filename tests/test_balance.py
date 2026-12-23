"""Mass tests: results stay plausible, and every important rating matters.

Ranges are wide on purpose. They catch a broken engine, not a small tuning change.
"""
from statistics import mean

from footballsim.drills import OneOnOne
from footballsim.engine.assignments import ROUTE_NAMES
from footballsim.engine.players import ReceiverTendencies, make_cb, make_qb, make_wr


def reps(route, n=300, press=False, **players):
    session = OneOnOne(seed=5, **players)
    return [session.run(route, press) for _ in range(n)]


def catch_rate(results):
    return mean(r.outcome == "catch" for r in results)


def test_overall_numbers_are_plausible():
    results = [r for route in ROUTE_NAMES for press in (False, True)
               for r in reps(route, 60, press)]
    thrown = [r for r in results if r.throw_time is not None]
    # Lower than in a game: every route gets the same number of throws, and half of them are deep.
    assert 0.42 < catch_rate(thrown) < 0.72
    assert 0.005 < mean(r.outcome == "interception" for r in thrown) < 0.05
    assert 0.02 < mean(r.detail == "drop" for r in thrown) < 0.09
    assert 1.8 < mean(r.separation_at_arrival for r in thrown) < 3.4


def test_deep_balls_are_harder_than_short_ones():
    assert catch_rate(reps("go")) < catch_rate(reps("hitch"))


def test_receiver_speed_beats_the_corner_deep():
    assert catch_rate(reps("go", wr=make_wr(speed=70))) < catch_rate(reps("go", wr=make_wr(speed=98)))


def test_better_corner_allows_less():
    good = make_cb(speed=94, man_coverage=97, awareness=95, ball_skills=92)
    bad = make_cb(speed=78, man_coverage=55, awareness=55, ball_skills=50)
    assert catch_rate(reps("slant", cb=good)) < catch_rate(reps("slant", cb=bad))


def test_accuracy_and_hands_matter():
    assert catch_rate(reps("dig", qb=make_qb(accuracy=50))) < catch_rate(reps("dig", qb=make_qb(accuracy=97)))
    assert catch_rate(reps("dig", wr=make_wr(catching=45))) < catch_rate(reps("dig", wr=make_wr(catching=97)))


def test_biting_on_a_fake_costs_separation():
    results = [r for r in reps("sluggo") if r.throw_time is not None]
    bit = [r.separation_at_arrival for r in results if r.log.first("bit_on_fake")]
    stayed = [r.separation_at_arrival for r in results if not r.log.first("bit_on_fake")]
    assert mean(bit) > mean(stayed) + 2


def test_corner_learns_a_release_habit():
    def mirror_rate(wr):
        presses = [r.log.first("press") for r in reps("dig", 400, press=True, wr=wr)]
        return mean(p.data["corner_won"] for p in presses if p and p.data["technique"] == "mirror")

    assert mirror_rate(make_wr(tendencies=ReceiverTendencies("outside"))) > mirror_rate(make_wr()) + 0.1


def test_winning_the_press_puts_the_receiver_behind():
    results = [r for r in reps("dig", press=True) if r.log.first("press") and r.throw_time]
    late = {won: mean(r.throw_time for r in results
                      if r.log.first("press").data["corner_won"] is won) for won in (True, False)}
    assert late[True] > late[False] + 0.1
