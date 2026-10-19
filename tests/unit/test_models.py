from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from stadium_pulse.models import (
    BaseballDetails,
    Bases,
    DataSource,
    FootballDetails,
    Game,
    GameStatus,
    HockeyDetails,
    Side,
    Sport,
    Team,
)

NOW = datetime(2026, 10, 19, tzinfo=UTC)
BOS = Team(id="bos", abbreviation="BOS", name="Boston")
TOR = Team(id="tor", abbreviation="TOR", name="Toronto")


def _game(**kw: object) -> Game:
    base = dict(id="g1", sport=Sport.NHL, home=TOR, away=BOS, status=GameStatus.IN_PROGRESS,
                scheduled_start=NOW, source=DataSource.SIMULATED, fetched_at=NOW)
    return Game.model_validate({**base, **kw})


def test_missing_values_stay_unknown() -> None:
    game = _game()
    assert game.home_score is None and game.away_score is None
    assert game.scoring_plays is None
    assert game.details is None
    mlb = BaseballDetails()
    assert mlb.bases is None and mlb.outs is None


def test_details_discriminated_by_kind() -> None:
    game = _game(details={"kind": "nfl", "quarter": 2, "possession": "home"})
    assert isinstance(game.details, FootballDetails)
    round_tripped = Game.model_validate_json(game.model_dump_json())
    assert round_tripped == game
    hockey = _game(details={"kind": "nhl", "period": 3})
    assert isinstance(hockey.details, HockeyDetails)


@pytest.mark.parametrize(
    "bad",
    [
        {"home_score": -1},
        {"details": {"kind": "mlb", "outs": 4}},
        {"details": {"kind": "nfl", "down": 5}},
        {"details": {"kind": "nfl", "ball_yards_from_home_goal": 101}},
        {"details": {"kind": "nfl", "possession": "nobody"}},
        {"details": {"kind": "nhl", "home_skaters": 9}},
        {"unexpected_field": 1},
    ],
)
def test_invalid_values_rejected(bad: dict) -> None:
    with pytest.raises(ValidationError):
        _game(**bad)


def test_team_colour_validation() -> None:
    with pytest.raises(ValidationError):
        Team(id="x", abbreviation="X", name="X", primary_color="red")


def test_side_helpers() -> None:
    game = _game(home_score=2, away_score=1)
    assert game.score(Side.HOME) == 2
    assert game.team(Side.AWAY) is BOS
    assert game.side_of("bos") is Side.AWAY
    assert game.side_of("NYR") is None
    assert Side.HOME.other is Side.AWAY


def test_bases_partial_knowledge() -> None:
    assert Bases(first=True, second=False, third=False).fully_known
    assert not Bases(first=True).fully_known


def test_status_predicates() -> None:
    assert GameStatus.BREAK.is_live
    assert not GameStatus.FINAL.is_live
    assert GameStatus.PREGAME.is_upcoming
