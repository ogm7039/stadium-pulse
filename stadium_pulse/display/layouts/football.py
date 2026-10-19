from __future__ import annotations

import math

from stadium_pulse.display.draw import draw_text
from stadium_pulse.display.framebuffer import (
    AMBER,
    FIELD_GREEN,
    GRAY,
    WHITE,
    YELLOW,
    FrameBuffer,
)
from stadium_pulse.display.layouts.common import (
    STATUS_Y,
    RenderSettings,
    draw_team_rows,
    side_color,
)
from stadium_pulse.models import FootballDetails, Game, GameStatus, Side
from stadium_pulse.sports.football.field import (
    attack_direction,
    left_end_zone_owner,
    spot_label,
    to_display_axis,
)

DOWN_Y = 24
BAR_Y = 30  # two-pixel-high mini field on rows 30-31
BAR_FIELD_X, BAR_FIELD_W = 2, 60


def quarter_text(d: FootballDetails | None) -> str:
    if d is None or d.quarter is None:
        return "--"
    return f"Q{d.quarter}" if d.quarter <= 4 else "OT" if d.quarter == 5 else f"{d.quarter - 4}OT"


def down_text(game: Game, d: FootballDetails) -> str | None:
    if d.down is None:
        return None
    togo = "G" if d.goal_to_go else ("?" if d.yards_to_go is None else str(d.yards_to_go))
    text = f"{d.down}&{togo}"
    if d.ball_yards_from_home_goal is not None:
        side, line = spot_label(d.ball_yards_from_home_goal)
        text += f" {game.team(side).abbreviation} {line}" if side else " 50"
    return text


def _bar_x(x: float) -> int:
    return BAR_FIELD_X + min(BAR_FIELD_W - 1, math.floor(x * BAR_FIELD_W / 100))


def draw_field_bar(fb: FrameBuffer, game: Game, d: FootballDetails | None, settings: RenderSettings) -> None:
    orientation = settings.football_orientation
    possession = Side(d.possession) if d and d.possession else None
    left_owner = left_end_zone_owner(orientation, possession)
    for x in range(BAR_FIELD_X, BAR_FIELD_X + BAR_FIELD_W):
        fb.fill_rect(x, BAR_Y, 1, 2, FIELD_GREEN)
    if left_owner is not None:
        fb.fill_rect(0, BAR_Y, 2, 2, side_color(game, left_owner))
        fb.fill_rect(62, BAR_Y, 2, 2, side_color(game, left_owner.other))
    if d is None or d.ball_yards_from_home_goal is None:
        return
    x = to_display_axis(d.ball_yards_from_home_goal, orientation, possession)
    if x is None:
        return
    direction = attack_direction(orientation, possession)
    if d.yards_to_go is not None and direction is not None and not d.goal_to_go:
        target = x + direction * d.yards_to_go
        if 0 <= target <= 100:
            fb.fill_rect(_bar_x(target), BAR_Y, 1, 2, YELLOW)
    fb.fill_rect(_bar_x(x), BAR_Y, 1, 2, WHITE)


def render(fb: FrameBuffer, game: Game, settings: RenderSettings) -> None:
    d = game.details if isinstance(game.details, FootballDetails) else None
    possession = Side(d.possession) if d and d.possession and game.status.is_live else None
    draw_team_rows(fb, game, marker=possession)
    if game.status is GameStatus.FINAL:
        label = "FINAL/OT" if d and (d.quarter or 0) > 4 else "FINAL"
        draw_text(fb, 1, STATUS_Y, label, WHITE)
        return
    if game.status is GameStatus.BREAK or (d and d.in_halftime):
        draw_text(fb, 1, STATUS_Y, "HALFTIME" if d and d.in_halftime else "BREAK", AMBER)
    else:
        draw_text(fb, 1, STATUS_Y, quarter_text(d), WHITE)
        clock = d.clock if d and d.clock else "--:--"
        draw_text(fb, 62, STATUS_Y, clock, WHITE if d and d.clock else GRAY, align="right")
        if d is not None:
            text = down_text(game, d)
            if text:
                draw_text(fb, 1, DOWN_Y, text, YELLOW if d.red_zone else WHITE)
    draw_field_bar(fb, game, d, settings)
