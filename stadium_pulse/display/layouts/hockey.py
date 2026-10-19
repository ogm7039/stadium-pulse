from __future__ import annotations

from stadium_pulse.display.draw import draw_text
from stadium_pulse.display.framebuffer import AMBER, GRAY, WHITE, YELLOW, FrameBuffer
from stadium_pulse.display.layouts.common import (
    DETAIL_Y,
    STATUS_Y,
    draw_team_rows,
    ordinal,
)
from stadium_pulse.models import Game, GameStatus, HockeyDetails, Side


def period_text(d: HockeyDetails | None) -> str:
    if d is None or d.period is None:
        return "--"
    if d.period_label:
        return d.period_label.upper()[:4]
    if d.period <= 3:
        return ordinal(d.period)
    return "OT" if d.period == 4 else "SO" if d.period == 5 else f"{d.period - 3}OT"


def strength_text(game: Game, d: HockeyDetails | None) -> str | None:
    """'PP TOR' / 'EN BOS' only when the provider reports the situation."""
    if d is None:
        return None
    for side, empty in ((Side.HOME, d.home_empty_net), (Side.AWAY, d.away_empty_net)):
        if empty:
            return f"EN {game.team(side).abbreviation}"
    if d.home_skaters is not None and d.away_skaters is not None:
        if d.home_skaters > d.away_skaters:
            return f"PP {game.home.abbreviation}"
        if d.away_skaters > d.home_skaters:
            return f"PP {game.away.abbreviation}"
    return None


def render(fb: FrameBuffer, game: Game) -> None:
    d = game.details if isinstance(game.details, HockeyDetails) else None
    draw_team_rows(fb, game)
    period = period_text(d)
    if game.status is GameStatus.FINAL:
        label = "FINAL" if d is None or (d.period or 0) <= 3 else f"FINAL/{period}"
        draw_text(fb, 1, STATUS_Y, label, WHITE)
        return
    if game.status is GameStatus.BREAK or (d and d.in_intermission):
        draw_text(fb, 1, STATUS_Y, f"{period} INT", AMBER)
        return
    draw_text(fb, 1, STATUS_Y, period, WHITE)
    clock = d.clock if d and d.clock else "--:--"
    draw_text(fb, 62, STATUS_Y, clock, WHITE if d and d.clock else GRAY, align="right")
    strength = strength_text(game, d)
    if strength:
        draw_text(fb, 1, DETAIL_Y + 1, strength, YELLOW)
