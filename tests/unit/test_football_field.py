from __future__ import annotations

import pytest

from stadium_pulse.models import FootballDetails, Side
from stadium_pulse.sports.football.field import (
    StripLayout,
    ball_markers,
    left_end_zone_owner,
    spot_label,
    to_display_axis,
    yards_from_home_goal,
)

LAYOUT = StripLayout(field_leds=100, endzone_leds=1)


def test_spot_conversion_round_trip() -> None:
    assert yards_from_home_goal(Side.HOME, 25) == 25
    assert yards_from_home_goal(Side.AWAY, 25) == 75
    assert yards_from_home_goal(Side.AWAY, 50) == 50
    assert spot_label(75) == (Side.AWAY, 25)
    assert spot_label(12) == (Side.HOME, 12)
    assert spot_label(50) == (None, 50)
    with pytest.raises(ValueError):
        yards_from_home_goal(Side.HOME, 51)


def test_strip_layout_sections() -> None:
    assert LAYOUT.total == 102
    assert list(LAYOUT.left_end_zone) == [0]
    assert list(LAYOUT.right_end_zone) == [101]
    assert LAYOUT.field == range(1, 101)
    assert LAYOUT.index_for(0) == 1
    assert LAYOUT.index_for(99.5) == 100
    assert LAYOUT.index_for(100) == 100  # goal line stays on the field section
    with pytest.raises(ValueError):
        LAYOUT.index_for(-1)


def test_scaled_strip() -> None:
    small = StripLayout(field_leds=50, endzone_leds=2)
    assert small.total == 54
    assert small.index_for(0) == 2
    assert small.index_for(50) == 27
    assert small.index_for(100) == 51


def test_possession_orientation_offense_moves_right() -> None:
    # Away team on its own 25 is absolute 75 but drawn 25 yards from the left.
    assert to_display_axis(75, "possession", Side.AWAY) == 25
    assert to_display_axis(75, "possession", Side.HOME) == 75
    assert to_display_axis(75, "possession", None) is None
    assert to_display_axis(75, "fixed", None) == 75
    assert left_end_zone_owner("fixed", Side.AWAY) is Side.HOME
    assert left_end_zone_owner("possession", Side.AWAY) is Side.AWAY


def _details(**kw: object) -> FootballDetails:
    return FootballDetails.model_validate(kw)


def test_ball_and_first_down_markers() -> None:
    # Away ball on own 25, 1st & 10.
    d = _details(possession="away", ball_yards_from_home_goal=75, down=1, yards_to_go=10)
    poss = ball_markers(d, LAYOUT, "possession")
    assert (poss.ball, poss.first_down) == (26, 36)
    fixed = ball_markers(d, LAYOUT, "fixed")
    assert (fixed.ball, fixed.first_down) == (76, 66)  # attacking leftward


def test_markers_missing_data() -> None:
    assert ball_markers(None, LAYOUT, "fixed").ball is None
    no_spot = _details(possession="home", down=1, yards_to_go=10)
    assert ball_markers(no_spot, LAYOUT, "fixed").ball is None
    # Possession orientation cannot place the ball without knowing possession.
    no_poss = _details(ball_yards_from_home_goal=40)
    assert ball_markers(no_poss, LAYOUT, "possession").ball is None
    assert ball_markers(no_poss, LAYOUT, "fixed").ball == 41


def test_goal_to_go_has_no_first_down_marker() -> None:
    d = _details(possession="home", ball_yards_from_home_goal=95, down=1, yards_to_go=5,
                 goal_to_go=True)
    assert ball_markers(d, LAYOUT, "fixed").first_down is None
