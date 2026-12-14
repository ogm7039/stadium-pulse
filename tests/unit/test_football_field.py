from __future__ import annotations

import pytest

from stadium_pulse.models import FootballDetails, Side
from stadium_pulse.sports.football.field import (
    attack_direction,
    first_down_line,
    spot_label,
    yards_from_home_goal,
)


def test_spot_conversion_round_trip() -> None:
    assert yards_from_home_goal(Side.HOME, 25) == 25
    assert yards_from_home_goal(Side.AWAY, 25) == 75
    assert yards_from_home_goal(Side.AWAY, 50) == 50
    assert spot_label(75) == (Side.AWAY, 25)
    assert spot_label(12) == (Side.HOME, 12)
    assert spot_label(50) == (None, 50)
    with pytest.raises(ValueError):
        yards_from_home_goal(Side.HOME, 51)
    with pytest.raises(ValueError):
        spot_label(101)


def test_attack_direction() -> None:
    assert attack_direction(Side.HOME) == 1
    assert attack_direction(Side.AWAY) == -1
    assert attack_direction(None) is None


def _details(**kw: object) -> FootballDetails:
    return FootballDetails.model_validate(kw)


def test_first_down_line_follows_the_offense() -> None:
    away = _details(possession="away", ball_yards_from_home_goal=75, down=1, yards_to_go=10)
    assert first_down_line(away) == 65
    home = _details(possession="home", ball_yards_from_home_goal=30, down=3, yards_to_go=4)
    assert first_down_line(home) == 34


def test_first_down_line_unknown_or_not_shown() -> None:
    assert first_down_line(_details(possession="home", down=1, yards_to_go=10)) is None
    assert first_down_line(_details(ball_yards_from_home_goal=40, yards_to_go=10)) is None
    assert first_down_line(_details(possession="home", ball_yards_from_home_goal=40)) is None
    goal = _details(possession="home", ball_yards_from_home_goal=95, down=1, yards_to_go=5,
                    goal_to_go=True)
    assert first_down_line(goal) is None
