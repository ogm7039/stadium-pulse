"""Pure function from "what we know" to a 64x32 frame. No I/O, no hardware."""

from __future__ import annotations

from datetime import datetime

from stadium_pulse.core.orchestrator import GameView
from stadium_pulse.display.celebrations import Celebration
from stadium_pulse.display.draw import draw_text
from stadium_pulse.display.framebuffer import DIM, GRAY, FrameBuffer
from stadium_pulse.display.layouts import baseball, football, hockey
from stadium_pulse.display.layouts.common import (
    RenderSettings,
    draw_health_marker,
    render_message,
    render_not_started,
)
from stadium_pulse.models import Freshness, GameStatus, Sport


def render_view(
    view: GameView | None,
    now: datetime,
    settings: RenderSettings,
    celebration: Celebration | None = None,
    message: list[str] | None = None,
) -> FrameBuffer:
    fb = FrameBuffer()
    if message:
        render_message(fb, message)
        return fb
    if celebration is not None and celebration.active(now):
        celebration.render(fb, now)
        return fb
    if view is None or view.game is None:
        _render_idle(fb, view, now, settings)
        return fb

    game = view.game
    if game.status.is_upcoming or game.status in (GameStatus.POSTPONED, GameStatus.CANCELLED):
        render_not_started(fb, game, now, settings)
    elif game.sport is Sport.NHL:
        hockey.render(fb, game)
    elif game.sport is Sport.NFL:
        football.render(fb, game, settings)
    else:
        baseball.render(fb, game)
    draw_health_marker(fb, view.health)
    return fb


def _render_idle(fb: FrameBuffer, view: GameView | None, now: datetime, settings: RenderSettings) -> None:
    local = now.astimezone(settings.tz)
    hour = local.hour % 12 or 12
    clock = f"{hour}:{local.minute:02d}"
    if view is not None and view.health.freshness is Freshness.UNAVAILABLE:
        render_message(fb, ["NO DATA", "RETRYING"], GRAY)
    else:
        render_message(fb, ["NO GAMES"], GRAY)
    draw_text(fb, 32, 26, clock, DIM, align="center")
