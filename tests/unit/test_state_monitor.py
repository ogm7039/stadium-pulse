from __future__ import annotations

from datetime import UTC, datetime

import pytest

from stadium_pulse.core.events import (
    BaseOccupancyChanged,
    Event,
    GoalScored,
    RunsScored,
    TouchdownScored,
)
from stadium_pulse.core.state_monitor import GameTracker
from stadium_pulse.models import Bases, GameStatus, ScoreKind, ScoringPlay, Side, Sport
from stadium_pulse.providers.mock import scenarios_mlb, scenarios_nfl, scenarios_nhl
from stadium_pulse.sports.registry import default_rules
from tests.helpers import make_game, types

BASE = datetime(2026, 10, 19, 23, 0, tzinfo=UTC)


def replay(frames: list) -> list[Event]:  # noqa: ANN001
    tracker = GameTracker(default_rules())
    events: list[Event] = []
    for frame in frames:
        events += tracker.update(frame)
    return events


def test_first_snapshot_is_baseline_even_mid_game() -> None:
    tracker = GameTracker(default_rules())
    live = make_game(home_score=3, away_score=2, scoring_plays=())
    assert tracker.update(live) == []
    assert tracker.update(live) == []  # repeated state: still nothing


def test_switching_games_rebaselines() -> None:
    tracker = GameTracker(default_rules())
    tracker.update(make_game("a", home_score=0, away_score=0, scoring_plays=()))
    other = make_game("b", away="NYR", home="MTL", home_score=4, away_score=0, scoring_plays=())
    assert tracker.update(other) == []


def test_resync_suppresses_goals_missed_during_outage() -> None:
    tracker = GameTracker(default_rules())
    tracker.update(make_game(home_score=0, away_score=0, scoring_plays=()))
    play = ScoringPlay(id="x", side=Side.HOME, kind=ScoreKind.GOAL, points=1)
    after = make_game(home_score=1, away_score=0, scoring_plays=(play,))
    assert tracker.update(after, resync=True) == []
    assert tracker.update(after) == []


def test_nhl_scenario_events() -> None:
    events = replay(scenarios_nhl.bos_at_tor(BASE))
    goals = [e for e in events if isinstance(e, GoalScored)]
    assert [(g.side, g.confirmed) for g in goals] == [
        (Side.AWAY, True), (Side.HOME, False), (Side.AWAY, True), (Side.AWAY, True)
    ]
    counts = types(events)
    assert counts["game_started"] == 1
    assert counts["game_final"] == 1
    assert counts["period_changed"] == 2  # missing period mid-game is not a change
    assert counts["break_started"] == 2
    assert counts["score_changed"] == 4


def test_nfl_scenario_events() -> None:
    events = replay(scenarios_nfl.buf_at_ne(BASE))
    tds = [e for e in events if isinstance(e, TouchdownScored)]
    assert [(t.side, t.confirmed) for t in tds] == [(Side.AWAY, True), (Side.HOME, False)]
    counts = types(events)
    assert counts["field_goal_scored"] == 1
    assert counts["possession_changed"] == 5
    assert counts["period_changed"] == 3
    assert counts["break_started"] == 1


def test_mlb_scenario_events() -> None:
    events = replay(scenarios_mlb.nyy_at_bos(BASE))
    runs = [e for e in events if isinstance(e, RunsScored)]
    assert [(r.side, r.runs, r.home_run, r.confirmed) for r in runs] == [
        (Side.AWAY, 1, False, True), (Side.HOME, 2, True, True)
    ]
    counts = types(events)
    assert counts["base_occupancy_changed"] == 9
    assert counts["inning_changed"] == 3


def test_stolen_base_changes_bases_without_score_change() -> None:
    frames = scenarios_mlb.nyy_at_bos(BASE)
    walk = next(f for f in frames if f.status_detail == "Walk")
    steal = next(f for f in frames if f.status_detail.startswith("Stolen"))
    tracker = GameTracker(default_rules())
    tracker.update(walk)
    events = tracker.update(steal)
    assert types(events) == {"base_occupancy_changed": 1}
    change = events[0]
    assert isinstance(change, BaseOccupancyChanged)
    assert change.bases == Bases(first=False, second=True, third=False)


def test_missing_bases_do_not_reset_or_fire() -> None:
    def mlb(bases: dict | None):  # noqa: ANN202
        return make_game(sport=Sport.MLB, home_score=0, away_score=0, scoring_plays=(),
                         details={"kind": "mlb", "bases": bases})

    on_first = {"first": True, "second": False, "third": False}
    tracker = GameTracker(default_rules())
    tracker.update(mlb(on_first))
    assert tracker.update(mlb(None)) == []
    assert tracker.update(mlb({"first": True})) == []  # partially known
    assert tracker.update(mlb(on_first)) == []  # unchanged vs last known


@pytest.mark.parametrize("status", [GameStatus.IN_PROGRESS, GameStatus.FINAL])
def test_no_start_event_when_first_seen_live_or_final(status: GameStatus) -> None:
    tracker = GameTracker(default_rules())
    tracker.update(make_game(status=status, home_score=1, away_score=1, scoring_plays=()))
    assert tracker.update(make_game(status=status, home_score=1, away_score=1,
                                    scoring_plays=())) == []


def test_unknown_status_does_not_retrigger_start() -> None:
    tracker = GameTracker(default_rules())
    kw = dict(home_score=0, away_score=0, scoring_plays=())
    tracker.update(make_game(status=GameStatus.SCHEDULED, **kw))
    assert types(tracker.update(make_game(status=GameStatus.IN_PROGRESS, **kw))) == {
        "game_started": 1}
    assert tracker.update(make_game(status=GameStatus.UNKNOWN, **kw)) == []
    assert tracker.update(make_game(status=GameStatus.IN_PROGRESS, **kw)) == []


def test_implausible_inferred_jump_is_not_celebrated() -> None:
    tracker = GameTracker(default_rules())
    tracker.update(make_game(home_score=0, away_score=0, scoring_plays=None))
    events = tracker.update(make_game(home_score=5, away_score=0, scoring_plays=None))
    assert types(events) == {"score_changed": 1}
