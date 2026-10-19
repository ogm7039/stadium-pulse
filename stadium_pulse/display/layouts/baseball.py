from __future__ import annotations

from stadium_pulse.display.draw import (
    DIAMOND_FILLED,
    DIAMOND_OUTLINE,
    draw_bitmap,
    draw_dot,
    draw_text,
)
from stadium_pulse.display.framebuffer import AMBER, DIM, GRAY, GREEN, RED, WHITE, YELLOW, FrameBuffer
from stadium_pulse.display.layouts.common import STATUS_Y, draw_team_rows, ordinal
from stadium_pulse.models import BaseballDetails, Game, GameStatus

SCORE_RIGHT = 32
# Top-left corners of the 5x5 base diamonds.
SECOND_BASE = (46, 1)
THIRD_BASE = (40, 7)
FIRST_BASE = (52, 7)
COUNT_Y = 26


def inning_text(d: BaseballDetails | None) -> str:
    if d is None or d.inning is None:
        return "--"
    if d.half is None:
        return ordinal(d.inning)
    if d.between_halves:
        return f"{'MID' if d.half == 'top' else 'END'} {d.inning}"
    return f"{'TOP' if d.half == 'top' else 'BOT'} {d.inning}"


def draw_bases(fb: FrameBuffer, d: BaseballDetails | None) -> None:
    bases = d.bases if d else None
    for occupied, (x, y) in (
        (bases.first if bases else None, FIRST_BASE),
        (bases.second if bases else None, SECOND_BASE),
        (bases.third if bases else None, THIRD_BASE),
    ):
        if occupied is None:
            draw_bitmap(fb, x, y, DIAMOND_OUTLINE, DIM)
        elif occupied:
            draw_bitmap(fb, x, y, DIAMOND_FILLED, YELLOW)
        else:
            draw_bitmap(fb, x, y, DIAMOND_OUTLINE, GRAY)
    if bases is None or not bases.fully_known:
        draw_text(fb, 47, 9, "?", GRAY)


def _dots(fb: FrameBuffer, x: int, label: str, value: int | None, count: int, color: tuple) -> None:
    draw_text(fb, x, COUNT_Y, label, GRAY)
    for i in range(count):
        lit = value is not None and i < value
        draw_dot(fb, x + 4 + i * 3, COUNT_Y + 2, color if lit else DIM)


def render(fb: FrameBuffer, game: Game) -> None:
    d = game.details if isinstance(game.details, BaseballDetails) else None
    draw_team_rows(fb, game, score_right=SCORE_RIGHT)
    if game.status is GameStatus.FINAL:
        extra = d is not None and d.inning is not None and d.inning > 9
        draw_text(fb, 1, STATUS_Y, f"FINAL/{d.inning}" if extra and d else "FINAL", WHITE)
        return
    draw_bases(fb, d)
    between = game.status is GameStatus.BREAK or (d is not None and d.between_halves)
    draw_text(fb, 1, STATUS_Y, inning_text(d), AMBER if between else WHITE)
    if between:
        return
    _dots(fb, 1, "B", d.balls if d else None, 3, GREEN)
    _dots(fb, 18, "S", d.strikes if d else None, 2, RED)
    _dots(fb, 32, "O", d.outs if d else None, 2, RED)
    if d is not None and d.outs is None:
        draw_text(fb, 62, COUNT_Y, "?", GRAY, align="right")
