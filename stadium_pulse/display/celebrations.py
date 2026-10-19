"""Full-screen celebration animations triggered by scoring events."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from stadium_pulse.core.events import (
    Event,
    FieldGoalScored,
    GoalScored,
    RunsScored,
    TouchdownScored,
)
from stadium_pulse.display.draw import draw_rect_outline, draw_text
from stadium_pulse.display.fonts import SMALL
from stadium_pulse.display.framebuffer import RGB, WHITE, FrameBuffer
from stadium_pulse.display.layouts.common import side_color
from stadium_pulse.models import Game

FLASH_PERIOD_S = 0.5


@dataclass(frozen=True)
class Celebration:
    lines: tuple[str, ...]
    color: RGB
    started: datetime
    duration: float
    caption: str | None = None

    def active(self, now: datetime) -> bool:
        return 0 <= (now - self.started).total_seconds() < self.duration

    def render(self, fb: FrameBuffer, now: datetime) -> None:
        elapsed = (now - self.started).total_seconds()
        flash_on = int(elapsed / FLASH_PERIOD_S) % 2 == 0
        text_color, border = (self.color, WHITE) if flash_on else (WHITE, self.color)
        fb.clear()
        draw_rect_outline(fb, 0, 0, 64, 32, border)
        scale = 2 if all(SMALL.text_width(line, 2) <= 60 for line in self.lines) else 1
        line_h = 5 * scale + 2
        block_h = len(self.lines) * line_h - 2 + (7 if self.caption else 0)
        y = 16 - block_h // 2
        for line in self.lines:
            draw_text(fb, 32, y, line, text_color, scale=scale, align="center")
            y += line_h
        if self.caption:
            draw_text(fb, 32, y + 1, self.caption, WHITE, align="center")


def celebration_for(event: Event, game: Game, now: datetime, duration: float) -> Celebration | None:
    """Return the animation for an event, or None if it does not warrant one."""
    if not isinstance(event, GoalScored | TouchdownScored | FieldGoalScored | RunsScored):
        return None
    team = game.team(event.side)
    color = side_color(game, event.side)
    caption = team.abbreviation
    if isinstance(event, GoalScored):
        lines: tuple[str, ...] = ("GOAL!",)
    elif isinstance(event, TouchdownScored):
        lines = ("TOUCH", "DOWN!")
        caption = None
    elif isinstance(event, FieldGoalScored):
        lines = ("FIELD", "GOAL")
        caption = None
    elif event.home_run and event.runs == 4:
        lines, caption = ("GRAND", "SLAM!"), None
    elif event.home_run:
        lines, caption = ("HOME", "RUN!"), None
    else:
        lines = ("RUN!",) if event.runs == 1 else (f"{event.runs} RUNS",)
        duration = min(duration, 3.0)
    return Celebration(lines=lines, color=color, started=now, duration=duration, caption=caption)
