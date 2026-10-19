"""Drawing primitives on a FrameBuffer."""

from __future__ import annotations

from typing import Literal

from stadium_pulse.display.fonts import SMALL, Font
from stadium_pulse.display.framebuffer import RGB, FrameBuffer

Align = Literal["left", "center", "right"]


def draw_text(
    fb: FrameBuffer,
    x: int,
    y: int,
    text: str,
    color: RGB,
    font: Font = SMALL,
    scale: int = 1,
    align: Align = "left",
) -> int:
    """Draw text with its top at ``y``. ``x`` is the left edge, centre or right
    edge depending on ``align``. Returns the drawn width in pixels."""
    width = font.text_width(text, scale)
    if align == "center":
        x -= width // 2
    elif align == "right":
        x -= width - 1
    cursor = x
    for ch in text:
        for row, bits in enumerate(font.glyph(ch)):
            for col, bit in enumerate(bits):
                if bit == "#":
                    fb.fill_rect(cursor + col * scale, y + row * scale, scale, scale, color)
        cursor += (font.width + font.spacing) * scale
    return width


def fit_text(text: str, max_width: int, font: Font = SMALL) -> str:
    """Truncate text so it fits within ``max_width`` pixels."""
    while text and font.text_width(text) > max_width:
        text = text[:-1]
    return text


DIAMOND_FILLED = ("..#..", ".###.", "#####", ".###.", "..#..")
DIAMOND_OUTLINE = ("..#..", ".#.#.", "#...#", ".#.#.", "..#..")


def draw_bitmap(fb: FrameBuffer, x: int, y: int, rows: tuple[str, ...], color: RGB) -> None:
    for dy, bits in enumerate(rows):
        for dx, bit in enumerate(bits):
            if bit == "#":
                fb.set(x + dx, y + dy, color)


def draw_dot(fb: FrameBuffer, x: int, y: int, color: RGB, size: int = 2) -> None:
    fb.fill_rect(x, y, size, size, color)


def draw_rect_outline(fb: FrameBuffer, x: int, y: int, w: int, h: int, color: RGB) -> None:
    for xx in range(x, x + w):
        fb.set(xx, y, color)
        fb.set(xx, y + h - 1, color)
    for yy in range(y, y + h):
        fb.set(x, yy, color)
        fb.set(x + w - 1, yy, color)
