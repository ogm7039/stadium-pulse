"""Colours for the LEDs and lamps.

Dark team colours are lifted so they still show on LEDs (navy at full
strength is nearly invisible on a WS2812). The LCD has its own palette in
``display/theme.py``.
"""

from __future__ import annotations

from stadium_pulse.models import Game, Side, Team

RGB = tuple[int, int, int]

BLACK: RGB = (0, 0, 0)
WHITE: RGB = (255, 255, 255)
YELLOW: RGB = (255, 220, 0)
FIELD_GREEN: RGB = (0, 60, 15)

MIN_TEAM_COLOR_DISTANCE = 90


def parse_hex(color: str) -> RGB:
    value = color.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def luminance(c: RGB) -> float:
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def distance(a: RGB, b: RGB) -> float:
    return sum((x - y) ** 2 for x, y in zip(a, b, strict=True)) ** 0.5


def scale(c: RGB, factor: float) -> RGB:
    return (int(c[0] * factor), int(c[1] * factor), int(c[2] * factor))


def readable(primary: str | None, secondary: str | None, fallback: RGB = WHITE) -> RGB:
    """The primary colour (secondary if primary is ~black), lifting dark
    colours so they still show up on LEDs."""
    candidates = [parse_hex(c) for c in (primary, secondary) if c]
    candidates = [c for c in candidates if luminance(c) >= 8]
    if not candidates:
        return fallback
    best = candidates[0]
    lum = luminance(best)
    if lum < 70:
        factor = 70 / lum
        best = (min(255, int(best[0] * factor)), min(255, int(best[1] * factor)),
                min(255, int(best[2] * factor)))
    return best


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
