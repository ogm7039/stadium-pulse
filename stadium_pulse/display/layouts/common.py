"""Layout pieces shared by every sport."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo

from stadium_pulse.display.draw import draw_dot, draw_text
from stadium_pulse.display.fonts import DIGITS, SMALL
from stadium_pulse.display.framebuffer import (
    AMBER,
    DIM,
    GRAY,
    RED,
    RGB,
    WHITE,
    YELLOW,
    FrameBuffer,
    distance,
    readable,
)
from stadium_pulse.models import DataHealth, Freshness, Game, GameStatus, Side, Team
from stadium_pulse.sports.football.field import Orientation

# Vertical bands of the standard "two team rows + status area" layout.
AWAY_ROW_Y = 1
HOME_ROW_Y = 10
STATUS_Y = 19
DETAIL_Y = 25


@dataclass(frozen=True)
class RenderSettings:
    tz: tzinfo
    football_orientation: Orientation = "possession"


MIN_TEAM_COLOR_DISTANCE = 90


def team_color(team: Team) -> RGB:
    return readable(team.primary_color, team.secondary_color)


def side_color(game: Game, side: Side) -> RGB:
    """Team colour for this matchup; the home team switches to its secondary
    colour (or white) when both teams' colours would look alike."""
    away = team_color(game.away)
    if side is Side.AWAY:
        return away
    home = team_color(game.home)
    if distance(away, home) >= MIN_TEAM_COLOR_DISTANCE:
        return home
    alt = readable(game.home.secondary_color, None)
    return alt if distance(away, alt) >= MIN_TEAM_COLOR_DISTANCE else WHITE


def score_text(score: int | None) -> str:
    return "-" if score is None else str(score)


def draw_team_rows(
    fb: FrameBuffer,
    game: Game,
    score_right: int = 62,
    marker: Side | None = None,
    marker_color: RGB = YELLOW,
) -> None:
    """Away on top, home below: abbreviation in team colour, big score at right."""
    for side, y in ((Side.AWAY, AWAY_ROW_Y), (Side.HOME, HOME_ROW_Y)):
        team = game.team(side)
        width = draw_text(fb, 1, y + 1, team.abbreviation[:3], side_color(game, side))
        if marker is side:
            draw_dot(fb, 1 + width + 2, y + 3, marker_color)
        score = game.score(side)
        draw_text(fb, score_right, y, score_text(score), WHITE if score is not None else GRAY,
                  font=DIGITS, align="right")


def draw_health_marker(fb: FrameBuffer, health: DataHealth) -> None:
    """Top-right corner pixel: amber = stale data, red = no data / errors."""
    if health.freshness is Freshness.STALE:
        fb.set(63, 0, AMBER)
    elif health.freshness is Freshness.UNAVAILABLE:
        fb.set(63, 0, RED)


def ordinal(n: int) -> str:
    suffix = {1: "ST", 2: "ND", 3: "RD"}.get(n if n < 20 else n % 10, "TH")
    return f"{n}{suffix}"


def format_start(start: datetime, now: datetime, tz: tzinfo) -> tuple[str, str]:
    """('7:05 PM', 'TODAY' | 'TMRW' | 'TUE 10/20') in the device's timezone."""
    local, today = start.astimezone(tz), now.astimezone(tz).date()
    hour = local.hour % 12 or 12
    time_text = f"{hour}:{local.minute:02d} {'AM' if local.hour < 12 else 'PM'}"
    if local.date() == today:
        day = "TODAY"
    elif local.date() == today + timedelta(days=1):
        day = "TMRW"
    else:
        day = f"{local:%a}".upper() + f" {local.month}/{local.day}"
    return time_text, day


def render_matchup_header(fb: FrameBuffer, game: Game, y: int = 2) -> None:
    away, home = game.away, game.home
    text_w = SMALL.text_width(f"{away.abbreviation} @ {home.abbreviation}")
    x = 32 - text_w // 2
    x += draw_text(fb, x, y, away.abbreviation, side_color(game, Side.AWAY)) + 1
    x += draw_text(fb, x, y, " @ ", GRAY) + 1
    draw_text(fb, x, y, home.abbreviation, side_color(game, Side.HOME))


def render_not_started(fb: FrameBuffer, game: Game, now: datetime, settings: RenderSettings) -> None:
    render_matchup_header(fb, game)
    if game.status in (GameStatus.POSTPONED, GameStatus.CANCELLED):
        draw_text(fb, 32, 13, "PPD" if game.status is GameStatus.POSTPONED else "CANCELED",
                  AMBER, align="center")
        return
    time_text, day = format_start(game.scheduled_start, now, settings.tz)
    draw_text(fb, 32, 12, time_text, WHITE, align="center")
    draw_text(fb, 32, 20, "PREGAME" if game.status is GameStatus.PREGAME else day, GRAY,
              align="center")
    draw_text(fb, 62, 27, game.sport.value.upper(), DIM, align="right")


def render_message(fb: FrameBuffer, lines: list[str], color: RGB = WHITE) -> None:
    total = len(lines) * 7 - 2
    y = 16 - total // 2
    for line in lines:
        draw_text(fb, 32, y, line, color, align="center")
        y += 7
