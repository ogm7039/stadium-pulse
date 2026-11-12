"""Draw a ``Board`` onto a 720x720 image. No decisions here, only geometry.

Layout (square screen): the two team rows fill the top half, full width; the
sport panel (count/outs, clock, down...) is centred in the bottom half.

Everything is laid out in screen pixels and drawn at ``SUPERSAMPLE`` times
the size, then scaled down: Pillow does not anti-alias shapes, and this keeps
diamonds, dots and text edges smooth.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PIL import Image, ImageDraw

from stadium_pulse.display.board import (
    BaseballPanel,
    Board,
    FootballPanel,
    HockeyPanel,
    Panel,
    StatusPanel,
    TeamRow,
)
from stadium_pulse.display.theme import (
    AMBER,
    BLACK,
    DIM,
    GRAY,
    HEIGHT,
    LIGHT,
    RGB,
    WHITE,
    WIDTH,
    font,
    text_on,
)
from stadium_pulse.models import Side, Sport, Team

SUPERSAMPLE = 2

# Team rows: the top half of the screen, full width, edge to edge.
ROW_X, ROW_W = 0, WIDTH
ROW_TOP, ROW_H = 0, HEIGHT // 4
LOGO_SIZE = 140
# Sport panel: the bottom half.
PANEL_TOP = ROW_TOP + 2 * ROW_H
PANEL_CX = WIDTH // 2
PANEL_CY = (PANEL_TOP + HEIGHT) // 2

# (sport, team, on_dark) -> logo; on_dark asks for the version made for dark backgrounds.
LogoLookup = Callable[[Sport, Team, bool], Image.Image | None]


def render_board(board: Board, logos: LogoLookup | None = None) -> Image.Image:
    canvas = _Canvas()
    if board.rows is None:
        _full_screen(canvas, board)
    else:
        for index, row in enumerate(board.rows):
            _team_row(canvas, row, ROW_TOP + index * ROW_H, logos)
        if board.panel is not None:
            _panel(canvas, board.panel, board.rows)
    if board.footer:
        canvas.text((WIDTH - 20, HEIGHT - 22), board.footer, 24, AMBER, anchor="rm")
    return canvas.finish()


# -- pieces ------------------------------------------------------------------------

def _team_row(canvas: _Canvas, row: TeamRow, top: int, logos: LogoLookup | None) -> None:
    canvas.rect(ROW_X, top, ROW_X + ROW_W, top + ROW_H, row.fill)
    mid = top + ROW_H // 2
    x = ROW_X + 44
    logo = logos(row.sport, row.team, row.text == WHITE) if logos else None
    if logo is not None:
        canvas.paste(logo, ROW_X + 32, top + (ROW_H - LOGO_SIZE) // 2, LOGO_SIZE)
        x = ROW_X + 32 + LOGO_SIZE + 28
    canvas.text((x, mid), row.team.abbreviation, 100, row.text, anchor="lm")
    canvas.text((ROW_X + ROW_W - 40, mid), row.score, 128, row.text, "bold", anchor="rm")


def _panel(canvas: _Canvas, panel: Panel, rows: Sequence[TeamRow]) -> None:
    if isinstance(panel, StatusPanel):
        _status(canvas, panel)
    elif isinstance(panel, BaseballPanel):
        _baseball(canvas, panel)
    elif isinstance(panel, HockeyPanel):
        _hockey(canvas, panel, rows)
    elif isinstance(panel, FootballPanel):
        _football(canvas, panel, rows)


def _status(canvas: _Canvas, p: StatusPanel) -> None:
    color = AMBER if p.tone == "warn" else WHITE
    if p.detail:
        canvas.text((PANEL_CX, PANEL_CY - 36), p.headline, 88, color, "bold")
        canvas.text((PANEL_CX, PANEL_CY + 56), p.detail, 42, GRAY)
    else:
        canvas.text((PANEL_CX, PANEL_CY), p.headline, 88, color, "bold")


def _baseball(canvas: _Canvas, p: BaseballPanel) -> None:
    # Diamond on the left: second on top, first to the right, third to the left.
    cx, cy, step, r = 230, PANEL_TOP + 112, 62, 41
    spots = ((cx + step, cy + step), (cx, cy), (cx - step, cy + step))
    for index, (x, y) in enumerate(spots):
        occupied = p.bases[index] if p.bases is not None else None
        points = [(x, y - r), (x + r, y), (x, y + r), (x - r, y)]
        if occupied is None:
            canvas.polygon(points, outline=GRAY, width=4)  # unknown: outline only
        else:
            canvas.polygon(points, fill=LIGHT if occupied else DIM)

    # Inning under the diamond: "▲ 3" / "▼ 3" / "MID 3".
    iy = PANEL_TOP + 288
    number = str(p.inning) if p.inning is not None else "?"
    if p.between:
        canvas.text((cx, iy), f"{p.between} {number}", 46, LIGHT)
    else:
        width = canvas.text_width(number, 50) + 40
        left = cx - width // 2
        if p.half == "top":
            canvas.polygon([(left, iy + 11), (left + 24, iy + 11), (left + 12, iy - 11)], fill=LIGHT)
        elif p.half == "bottom":
            canvas.polygon([(left, iy - 11), (left + 24, iy - 11), (left + 12, iy + 11)], fill=LIGHT)
        canvas.text((left + 40, iy), number, 50, LIGHT, anchor="lm")

    # Count and outs on the right.
    rx = 505
    if p.count is not None:
        canvas.text((rx, PANEL_TOP + 128), p.count, 100, LIGHT, "bold")
    if p.show_outs:
        oy = PANEL_TOP + 250
        for index, x in enumerate((rx - 38, rx + 38)):
            box = (x - 24, oy - 24, x + 24, oy + 24)
            if p.outs is None:
                canvas.ellipse(box, outline=GRAY, width=4)
            else:
                canvas.ellipse(box, fill=LIGHT if p.outs > index else DIM)


def _hockey(canvas: _Canvas, p: HockeyPanel, rows: Sequence[TeamRow]) -> None:
    if p.clock is None:
        canvas.text((PANEL_CX, PANEL_TOP + 100), f"END {p.period}" if p.note else p.period,
                    80, WHITE, "bold")
        if p.note:
            canvas.text((PANEL_CX, PANEL_TOP + 178), p.note, 38, GRAY)
    else:
        _label_value(canvas, PANEL_TOP + 100, p.period, p.clock)
    if p.shots is not None:
        away, home = p.shots
        y = PANEL_TOP + (222 if p.strength else 250) if p.clock is not None else PANEL_TOP + 250
        canvas.text((PANEL_CX, y), f"SHOTS  {away} – {home}", 44, GRAY)
    if p.strength and p.strength_side is not None:
        row = rows[0] if p.strength_side is Side.AWAY else rows[1]
        _pill(canvas, PANEL_CX, PANEL_TOP + (300 if p.shots is not None else 240),
              f"{p.strength}  {row.team.abbreviation}", row.fill)


def _football(canvas: _Canvas, p: FootballPanel, rows: Sequence[TeamRow]) -> None:
    if p.note:
        canvas.text((PANEL_CX, PANEL_CY), p.note, 80, WHITE, "bold")
        return
    # The LED strip shows the field; the screen keeps to clock, ball and down.
    _label_value(canvas, PANEL_TOP + 92, p.quarter, p.clock or "?")
    y = PANEL_TOP + 212
    if p.possession is not None:
        row = rows[0] if p.possession is Side.AWAY else rows[1]
        label = row.team.abbreviation
        if p.down:
            pill_w = canvas.text_width(label, PILL_TEXT) + 68
            down_w = canvas.text_width(p.down, 56)
            left = PANEL_CX - (pill_w + 22 + down_w) // 2
            _pill(canvas, left + pill_w // 2, y, label, row.fill, football=True)
            canvas.text((left + pill_w + 22, y), p.down, 56, WHITE, "semibold", anchor="lm")
        else:
            _pill(canvas, PANEL_CX, y, label, row.fill, football=True)
    elif p.down:
        canvas.text((PANEL_CX, y), p.down, 56, WHITE)
    if p.spot:
        canvas.text((PANEL_CX, PANEL_TOP + 298), f"BALL ON {p.spot}", 40, GRAY)


def _label_value(canvas: _Canvas, y: int, label: str, value: str) -> None:
    """Grey label + big white value on one baseline, centred as a pair: "2ND  12:41"."""
    lw, vw, gap = canvas.text_width(label, 56), canvas.text_width(value, 96, "bold"), 24
    left = PANEL_CX - (lw + gap + vw) // 2
    baseline = y + 35
    canvas.text((left, baseline), label, 56, GRAY, anchor="ls")
    canvas.text((left + lw + gap, baseline), value, 96, WHITE, "bold", anchor="ls")


PILL_TEXT = 40


def _pill(canvas: _Canvas, cx: int, cy: int, text: str, fill: RGB, football: bool = False) -> None:
    width = canvas.text_width(text, PILL_TEXT) + (68 if football else 44)
    left, half = cx - width // 2, 30
    canvas.rounded(left, cy - half, left + width, cy + half, half, fill)
    ink = text_on(fill)
    if football:
        canvas.ellipse((left + 16, cy - 9, left + 42, cy + 9), fill=ink)
        canvas.text((left + 52, cy), text, PILL_TEXT, ink, anchor="lm")
    else:
        canvas.text((cx, cy), text, PILL_TEXT, ink)


def _full_screen(canvas: _Canvas, board: Board) -> None:
    if board.clock:
        canvas.text((WIDTH // 2, HEIGHT // 2 - 40), board.clock, 180, WHITE, "bold")
        for index, line in enumerate(board.lines):
            canvas.text((WIDTH // 2, HEIGHT // 2 + 110 + index * 54), line, 46, GRAY)
        return
    lines = board.lines
    top = HEIGHT // 2 - (len(lines) - 1) * 55
    for index, line in enumerate(lines):
        canvas.text((WIDTH // 2, top + index * 110), line, 90, WHITE, "bold")


# -- drawing at SUPERSAMPLE x --------------------------------------------------------

class _Canvas:
    def __init__(self) -> None:
        s = SUPERSAMPLE
        self.image = Image.new("RGB", (WIDTH * s, HEIGHT * s), BLACK)
        self.draw = ImageDraw.Draw(self.image)

    @staticmethod
    def _s(*values: float) -> list[float]:
        return [v * SUPERSAMPLE for v in values]

    def rect(self, x0: float, y0: float, x1: float, y1: float, fill: RGB) -> None:
        self.draw.rectangle(self._s(x0, y0, x1, y1), fill=fill)

    def rounded(self, x0: float, y0: float, x1: float, y1: float, radius: float, fill: RGB) -> None:
        self.draw.rounded_rectangle(self._s(x0, y0, x1, y1), radius * SUPERSAMPLE, fill=fill)

    def polygon(self, points: Sequence[tuple[float, float]], fill: RGB | None = None,
                outline: RGB | None = None, width: int = 1) -> None:
        self.draw.polygon([(x * SUPERSAMPLE, y * SUPERSAMPLE) for x, y in points],
                          fill=fill, outline=outline, width=width * SUPERSAMPLE)

    def ellipse(self, box: tuple[float, float, float, float], fill: RGB | None = None,
                outline: RGB | None = None, width: int = 1) -> None:
        self.draw.ellipse(self._s(*box), fill=fill, outline=outline, width=width * SUPERSAMPLE)

    def text(self, xy: tuple[float, float], text: str, size: int, color: RGB,
             weight: str = "semibold", anchor: str = "mm") -> None:
        self.draw.text(tuple(self._s(*xy)), text, fill=color, anchor=anchor,
                       font=font(size * SUPERSAMPLE, weight))

    def text_width(self, text: str, size: int, weight: str = "semibold") -> int:
        return round(font(size * SUPERSAMPLE, weight).getlength(text) / SUPERSAMPLE)

    def paste(self, logo: Image.Image, x: int, y: int, size: int) -> None:
        box = size * SUPERSAMPLE
        fitted = logo.copy()
        fitted.thumbnail((box, box), Image.Resampling.LANCZOS)
        ox = x * SUPERSAMPLE + (box - fitted.width) // 2
        oy = y * SUPERSAMPLE + (box - fitted.height) // 2
        mask = fitted if fitted.mode == "RGBA" else None
        self.image.paste(fitted, (ox, oy), mask)

    def finish(self) -> Image.Image:
        return self.image.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
