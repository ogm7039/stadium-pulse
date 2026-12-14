"""Football field coordinates (documented in docs/football-field.md).

* The **absolute coordinate** ``y`` = yards from the HOME team's goal line,
  0..100. Home attacks toward 100, away toward 0. This is what the models store.
* The screen draws the field with the **home end zone on the left**, so its
  left-to-right axis is the same ``y``.
"""

from __future__ import annotations

from stadium_pulse.models import FootballDetails, Side


def yards_from_home_goal(territory: Side, yard_line: float) -> float:
    """Convert a broadcast-style spot ("NE 35" = territory NE, line 35)."""
    if not 0 <= yard_line <= 50:
        raise ValueError(f"yard line must be 0..50, got {yard_line}")
    return float(yard_line) if territory is Side.HOME else 100.0 - yard_line


def spot_label(y: float) -> tuple[Side | None, int]:
    """Inverse of :func:`yards_from_home_goal`: whose territory, which yard line."""
    if not 0 <= y <= 100:
        raise ValueError(f"field coordinate must be 0..100, got {y}")
    line = round(y)
    if line == 50:
        return None, 50
    return (Side.HOME, line) if line < 50 else (Side.AWAY, 100 - line)


def attack_direction(possession: Side | None) -> int | None:
    """+1 if the offense moves toward 100 (home), -1 toward 0 (away)."""
    if possession is None:
        return None
    return 1 if possession is Side.HOME else -1


def first_down_line(details: FootballDetails) -> float | None:
    """Where the line to gain is, or None: unknown, or goal to go (the goal line is it)."""
    y, to_go = details.ball_yards_from_home_goal, details.yards_to_go
    direction = attack_direction(Side(details.possession) if details.possession else None)
    if y is None or to_go is None or direction is None or details.goal_to_go:
        return None
    target = y + direction * to_go
    return target if 0 <= target <= 100 else None
