"""Football field coordinates and LED-strip mapping.

Coordinate system (documented in docs/football-field.md):

* **Absolute coordinate** ``y`` = yards from the HOME team's goal line, 0..100.
  Home attacks toward 100; away attacks toward 0. This is what the models store.
* **Display axis** ``x`` = yards from the LEFT goal line of the strip/screen, 0..100.
  - orientation ``"fixed"``: home defends the left end zone, so ``x = y``.
  - orientation ``"possession"``: the offense always attacks left -> right,
    so ``x`` = distance from the offense's own goal line.
* **Strip**: ``[left end zone LEDs][field LEDs][right end zone LEDs]``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from stadium_pulse.models import FootballDetails, Side

Orientation = Literal["possession", "fixed"]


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


def to_display_axis(y: float, orientation: Orientation, possession: Side | None) -> float | None:
    """Absolute coordinate -> left-to-right display axis. None if undeterminable."""
    if orientation == "fixed":
        return y
    if possession is None:
        return None
    return y if possession is Side.HOME else 100.0 - y


def attack_direction(orientation: Orientation, possession: Side | None) -> int | None:
    """+1 if the offense moves right on the display axis, -1 if left."""
    if possession is None:
        return None
    if orientation == "possession":
        return 1
    return 1 if possession is Side.HOME else -1


def left_end_zone_owner(orientation: Orientation, possession: Side | None) -> Side | None:
    """Team whose goal line is on the left (the end zone it defends)."""
    if orientation == "fixed":
        return Side.HOME
    return possession


@dataclass(frozen=True)
class StripLayout:
    field_leds: int = 100
    endzone_leds: int = 1

    @property
    def total(self) -> int:
        return self.field_leds + 2 * self.endzone_leds

    @property
    def left_end_zone(self) -> range:
        return range(0, self.endzone_leds)

    @property
    def right_end_zone(self) -> range:
        start = self.endzone_leds + self.field_leds
        return range(start, start + self.endzone_leds)

    @property
    def field(self) -> range:
        return range(self.endzone_leds, self.endzone_leds + self.field_leds)

    def index_for(self, x: float) -> int:
        """Display-axis yard (0..100) -> LED index within the field section."""
        if not 0 <= x <= 100:
            raise ValueError(f"display coordinate must be 0..100, got {x}")
        offset = min(self.field_leds - 1, math.floor(x * self.field_leds / 100))
        return self.endzone_leds + offset


@dataclass(frozen=True)
class BallMarkers:
    ball: int | None
    first_down: int | None


def ball_markers(
    details: FootballDetails | None,
    layout: StripLayout,
    orientation: Orientation,
) -> BallMarkers:
    """LED indices for the ball and line to gain; None where data is missing."""
    if details is None or details.ball_yards_from_home_goal is None:
        return BallMarkers(None, None)
    possession = Side(details.possession) if details.possession else None
    x = to_display_axis(details.ball_yards_from_home_goal, orientation, possession)
    if x is None:
        return BallMarkers(None, None)
    ball = layout.index_for(x)

    first_down = None
    direction = attack_direction(orientation, possession)
    if details.yards_to_go is not None and direction is not None and not details.goal_to_go:
        target = x + direction * details.yards_to_go
        if 0 <= target <= 100:
            first_down = layout.index_for(target)
    return BallMarkers(ball, first_down)
