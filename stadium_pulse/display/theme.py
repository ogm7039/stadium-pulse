"""Screen size, colours and fonts for the 960x320 LCD scoreboard."""

from __future__ import annotations

from functools import cache
from pathlib import Path

from PIL import ImageFont

from stadium_pulse.models import Team

WIDTH = 960
HEIGHT = 320

RGB = tuple[int, int, int]

BLACK: RGB = (0, 0, 0)
WHITE: RGB = (255, 255, 255)
INK: RGB = (17, 17, 17)  # text on light team colours
LIGHT: RGB = (226, 230, 234)  # bases, outs, primary panel text
GRAY: RGB = (140, 146, 154)  # secondary text
DIM: RGB = (58, 63, 71)  # empty bases, unused dots
NEUTRAL: RGB = (52, 57, 64)  # team row without a usable colour
AMBER: RGB = (255, 176, 32)
RED: RGB = (230, 57, 70)
YELLOW: RGB = (255, 214, 0)  # first-down line
TURF: RGB = (28, 92, 48)

FONT_DIR = Path(__file__).resolve().parent / "assets" / "fonts"


@cache
def font(size: int, weight: str = "semibold") -> ImageFont.FreeTypeFont:
    """Barlow (SIL OFL, bundled): "medium", "semibold" or "bold"."""
    name = {"medium": "Barlow-Medium.ttf", "semibold": "Barlow-SemiBold.ttf",
            "bold": "Barlow-Bold.ttf"}[weight]
    return ImageFont.truetype(str(FONT_DIR / name), size)


def parse_hex(color: str) -> RGB:
    value = color.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def luminance(c: RGB) -> float:
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def distance(a: RGB, b: RGB) -> float:
    return sum((x - y) ** 2 for x, y in zip(a, b, strict=True)) ** 0.5


MIN_ROW_LUMINANCE = 22  # darker rows vanish into the black background
MIN_MATCHUP_DISTANCE = 80  # closer than this and the two rows look alike


def _usable(color: str | None) -> RGB | None:
    if not color:
        return None
    rgb = parse_hex(color)
    return rgb if luminance(rgb) >= MIN_ROW_LUMINANCE else None


def team_fill(team: Team) -> RGB:
    """Row colour: the primary colour unless it is near-black, then the secondary."""
    return _usable(team.primary_color) or _usable(team.secondary_color) or NEUTRAL


def matchup_fills(away: Team, home: Team) -> tuple[RGB, RGB]:
    """(away, home) row colours; the home team switches to its secondary colour
    (or neutral grey) when both teams' colours would look alike."""
    a, h = team_fill(away), team_fill(home)
    if distance(a, h) >= MIN_MATCHUP_DISTANCE:
        return a, h
    alt = _usable(home.secondary_color)
    if alt is not None and distance(a, alt) >= MIN_MATCHUP_DISTANCE:
        return a, alt
    return a, NEUTRAL


def text_on(fill: RGB) -> RGB:
    return INK if luminance(fill) > 160 else WHITE
