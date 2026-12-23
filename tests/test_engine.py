"""Rules of the design that must hold on every play."""
import random
from dataclasses import fields, is_dataclass

import pytest

from footballsim.drills import OneOnOne
from footballsim.engine.actions import MoveAction
from footballsim.engine.assignments import ROUTE_NAMES
from footballsim.engine.geometry import Vec2
from footballsim.engine.players import PlayerCondition, make_wr
from footballsim.engine.resolvers.fatigue import FatigueModel
from footballsim.engine.resolvers.movement import (facing_factor, next_velocity, top_speed,
                                                   wanted_velocity)
from footballsim.engine.state import PlayerAgent, PlayState
from footballsim.engine.view import ViewBuilder


def test_same_seed_replays_the_same_session():
    a, b = OneOnOne(seed=9), OneOnOne(seed=9)
    for route in ROUTE_NAMES:
        assert a.run(route, press=True).log == b.run(route, press=True).log


def test_different_seeds_differ():
    assert OneOnOne(seed=1).run("post").log != OneOnOne(seed=2).run("post").log


def test_views_never_leak_the_truth(monkeypatch):
    def check(value):
        assert not isinstance(value, (PlayerAgent, PlayState))
        if is_dataclass(value):
            for f in fields(value):
                check(getattr(value, f.name))
        elif isinstance(value, dict):
            for v in value.values():
                check(v)
        elif isinstance(value, (list, tuple)):
            for v in value:
                check(v)

    build = ViewBuilder.build

    def checked(self, agent, state):
        view = build(self, agent, state)
        check(view)
        return view

    monkeypatch.setattr(ViewBuilder, "build", checked)
    OneOnOne(seed=4).run("sluggo", press=True)


def test_defender_is_late_to_a_break(monkeypatch):
    """Right after the break the corner must still believe the old direction."""
    stale = []
    build = ViewBuilder.build

    def watch(self, agent, state):
        view = build(self, agent, state)
        if agent.id == "CB":
            wr = state.agents["WR"]
            stale.append((view.agent("WR").velocity - wr.velocity).length > 1.0)
        return view

    monkeypatch.setattr(ViewBuilder, "build", watch)
    session = OneOnOne(seed=4)
    for route in ("slant", "post", "dig") * 4:
        session.run(route)
    assert any(stale) and not all(stale)
    assert 0.005 < sum(stale) / len(stale) < 0.3


@pytest.mark.parametrize("press", [False, True])
def test_every_rep_ends_cleanly(press):
    session = OneOnOne(seed=2)
    for _ in range(12):
        for route in ROUTE_NAMES:
            log = session.run(route, press).log
            assert log.end_reason in {"catch", "interception", "incomplete", "throw_away"}
            for before, after in zip(log.frames, log.frames[1:]):
                for id, (x, y) in after.players.items():
                    moved = Vec2(x, y) - Vec2(*before.players[id])
                    assert moved.length < 1.5      # nobody teleports


def test_forty_yard_dash():
    ratings = make_wr(speed=90).ratings
    position, velocity, time = Vec2(), Vec2(), 0.0
    while position.x < 40:
        wanted = wanted_velocity(position, MoveAction(Vec2(100, 0)), top_speed(ratings))
        velocity = next_velocity(velocity, wanted, ratings, 0.1)
        position, time = position + velocity * 0.1, time + 0.1
    assert 4.2 < time < 4.8


def test_backpedal_is_slower():
    assert facing_factor(Vec2(-1, 0), Vec2(1, 0)) < 0.7 < facing_factor(Vec2(1, 0), Vec2(1, 0))


def test_morale_stays_within_three_percent_and_spares_talent():
    model, condition = FatigueModel(), PlayerCondition(make_wr())
    base = condition.player.ratings
    for morale in (0, 100):
        r = model.effective(base, condition, morale)
        assert r.speed == base.speed
        assert abs(r.awareness / base.awareness - 1) <= 0.0301


def test_energy_drains_and_recovers():
    session = OneOnOne(seed=1)
    session.fatigue.recover = lambda *a: None
    session.run("go")
    tired = session.wr.energy
    assert tired < 1.0
    FatigueModel().recover(session.wr, 60)
    assert session.wr.energy > tired


def test_engine_has_no_global_randomness():
    random.seed(0)
    before = random.getstate()
    OneOnOne(seed=3).run("slant", press=True)
    assert random.getstate() == before


def test_a_ball_the_corner_tipped_is_not_a_drop():
    session = OneOnOne(seed=6)
    seen = 0
    for _ in range(300):
        rep = session.run("go")
        tip = rep.log.first("tipped")
        if tip and tip.data["player"] == "CB" and rep.outcome == "incomplete":
            seen += 1
            assert rep.detail == "broken_up"
    assert seen
