"""Draw a ``Board`` onto a 960x320 image. No decisions here, only geometry.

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
    FieldBar,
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
    TURF,
    WHITE,
    WIDTH,
    YELLOW,
    font,
    text_on,
)
from stadium_pulse.models import Side, Sport, Team

SUPERSAMPLE = 2

# Team rows (left): each takes half the screen height and starts at the left edge.
ROW_X, ROW_W = 0, 572
ROW_TOP, ROW_H, ROW_GAP = 0, HEIGHT // 2, 0
LOGO_SIZE = 120
# Sport panel (right).
PANEL_X0, PANEL_X1 = 604, 936
PANEL_CX = (PANEL_X0 + PANEL_X1) // 2

# (sport, team, on_dark) -> logo; on_dark asks for the version made for dark backgrounds.
LogoLookup = Callable[[Sport, Team, bool], Image.Image | None]


def render_board(board: Board, logos: LogoLookup | None = None) -> Image.Image:
    canvas = _Canvas()
    if board.rows is None:
        _full_screen(canvas, board)
    else:
        for index, row in enumerate(board.rows):
            _team_row(canvas, row, ROW_TOP + index * (ROW_H + ROW_GAP), logos)
        if board.panel is not None:
            _panel(canvas, board.panel, board.rows)
    if board.footer:
        canvas.text((PANEL_X1, HEIGHT - 18), board.footer, 20, AMBER, anchor="rm")
    return canvas.finish()


# -- pieces ------------------------------------------------------------------------

def _team_row(canvas: _Canvas, row: TeamRow, top: int, logos: LogoLookup | None) -> None:
    canvas.rect(ROW_X, top, ROW_X + ROW_W, top + ROW_H, row.fill)
    mid = top + ROW_H // 2
    x = ROW_X + 40
    logo = logos(row.sport, row.team, row.text == WHITE) if logos else None
    if logo is not None:
        canvas.paste(logo, ROW_X + 28, top + (ROW_H - LOGO_SIZE) // 2, LOGO_SIZE)
        x = ROW_X + 28 + LOGO_SIZE + 24
    canvas.text((x, mid), row.team.abbreviation, 84, row.text, anchor="lm")
    canvas.text((ROW_X + ROW_W - 32, mid), row.score, 104, row.text, "bold", anchor="rm")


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
        canvas.text((PANEL_CX, 135), p.headline, 64, color, "bold")
        canvas.text((PANEL_CX, 205), p.detail, 32, GRAY)
    else:
        canvas.text((PANEL_CX, 160), p.headline, 64, color, "bold")


def _baseball(canvas: _Canvas, p: BaseballPanel) -> None:
    # Diamond: second on top, first to the right, third to the left.
    cx, cy, step, r = 690, 132, 47, 31
    spots = ((cx + step, cy + step), (cx, cy), (cx - step, cy + step))
    for index, (x, y) in enumerate(spots):
        occupied = p.bases[index] if p.bases is not None else None
        points = [(x, y - r), (x + r, y), (x, y + r), (x - r, y)]
        if occupied is None:
            canvas.polygon(points, outline=GRAY, width=3)  # unknown: outline only
        else:
            canvas.polygon(points, fill=LIGHT if occupied else DIM)

    # Inning under the diamond: "▲ 3" / "▼ 3" / "MID 3".
    iy = 252
    number = str(p.inning) if p.inning is not None else "?"
    if p.between:
        canvas.text((cx, iy), f"{p.between} {number}", 34, LIGHT)
    else:
        width = canvas.text_width(number, 38) + 30
        left = cx - width // 2
        if p.half == "top":
            canvas.polygon([(left, iy + 8), (left + 18, iy + 8), (left + 9, iy - 8)], fill=LIGHT)
        elif p.half == "bottom":
            canvas.polygon([(left, iy - 8), (left + 18, iy - 8), (left + 9, iy + 8)], fill=LIGHT)
        canvas.text((left + 30, iy), number, 38, LIGHT, anchor="lm")

    # Count and outs on the right.
    rx = 862
    if p.count is not None:
        canvas.text((rx, 122), p.count, 66, LIGHT, "bold")
    if p.show_outs:
        for index, x in enumerate((rx - 26, rx + 26)):
            box = (x - 17, 205 - 17, x + 17, 205 + 17)
            if p.outs is None:
                canvas.ellipse(box, outline=GRAY, width=3)
            else:
                canvas.ellipse(box, fill=LIGHT if p.outs > index else DIM)


def _hockey(canvas: _Canvas, p: HockeyPanel, rows: Sequence[TeamRow]) -> None:
    if p.clock is None:
        canvas.text((PANEL_CX, 100), f"END {p.period}" if p.note else p.period, 58, WHITE, "bold")
        if p.note:
            canvas.text((PANEL_CX, 158), p.note, 28, GRAY)
    else:
        _label_value(canvas, 100, p.period, p.clock)
    if p.shots is not None:
        away, home = p.shots
        y = 215 if p.strength else 222
        canvas.text((PANEL_CX, y), f"SHOTS  {away} – {home}", 32, GRAY)
    if p.strength and p.strength_side is not None:
        row = rows[0] if p.strength_side is Side.AWAY else rows[1]
        _pill(canvas, PANEL_CX, 270 if p.shots is not None else 230,
              f"{p.strength}  {row.team.abbreviation}", row.fill)


def _football(canvas: _Canvas, p: FootballPanel, rows: Sequence[TeamRow]) -> None:
    if p.note:
        canvas.text((PANEL_CX, 160), p.note, 58, WHITE, "bold")
        return
    _label_value(canvas, 84, p.quarter, p.clock or "?")
    # Who has the ball, and the down.
    y = 158
    if p.possession is not None:
        row = rows[0] if p.possession is Side.AWAY else rows[1]
        label = row.team.abbreviation
        if p.down:
            pill_w = canvas.text_width(label, 30) + 52
            down_w = canvas.text_width(p.down, 40)
            left = PANEL_CX - (pill_w + 16 + down_w) // 2
            _pill(canvas, left + pill_w // 2, y, label, row.fill, football=True)
            canvas.text((left + pill_w + 16, y), p.down, 40, WHITE, "semibold", anchor="lm")
        else:
            _pill(canvas, PANEL_CX, y, label, row.fill, football=True)
    elif p.down:
        canvas.text((PANEL_CX, y), p.down, 40, WHITE)
    if p.spot:
        canvas.text((PANEL_CX, 208), f"BALL ON {p.spot}", 26, GRAY)
    if p.field is not None:
        _field(canvas, p.field, 246)


def _field(canvas: _Canvas, f: FieldBar, y: int) -> None:
    x0, x1, h = 640, 900, 26
    zone = (x1 - x0) // 12
    fx0, fx1 = x0 + zone, x1 - zone

    def at(yards: float) -> float:
        return fx0 + (fx1 - fx0) * yards / 100

    canvas.rect(x0, y - h // 2, x1, y + h // 2, TURF)
    canvas.rect(x0, y - h // 2, fx0, y + h // 2, f.left_zone or DIM)
    canvas.rect(fx1, y - h // 2, x1, y + h // 2, f.right_zone or DIM)
    for yard in range(10, 100, 10):
        canvas.rect(at(yard) - 0.5, y - h // 2, at(yard) + 0.5, y + h // 2, (60, 128, 80))
    if f.first_down is not None:
        canvas.rect(at(f.first_down) - 1.5, y - h // 2 - 4, at(f.first_down) + 1.5, y + h // 2 + 4, YELLOW)
    if f.ball is not None:
        bx = at(f.ball)
        canvas.ellipse((bx - 10, y - 6, bx + 10, y + 6), fill=(139, 69, 19), outline=WHITE, width=2)


def _label_value(canvas: _Canvas, y: int, label: str, value: str) -> None:
    """Grey label + big white value on one baseline, centred as a pair: "2ND  12:41"."""
    lw, vw, gap = canvas.text_width(label, 40), canvas.text_width(value, 66, "bold"), 18
    left = PANEL_CX - (lw + gap + vw) // 2
    baseline = y + 24
    canvas.text((left, baseline), label, 40, GRAY, anchor="ls")
    canvas.text((left + lw + gap, baseline), value, 66, WHITE, "bold", anchor="ls")


def _pill(canvas: _Canvas, cx: int, cy: int, text: str, fill: RGB, football: bool = False) -> None:
    size = 30
    width = canvas.text_width(text, size) + (52 if football else 32)
    left, top = cx - width // 2, cy - 22
    canvas.rounded(left, top, left + width, cy + 22, 22, fill)
    ink = text_on(fill)
    if football:
        canvas.ellipse((left + 12, cy - 7, left + 32, cy + 7), fill=ink)
        canvas.text((left + 40, cy), text, size, ink, anchor="lm")
    else:
        canvas.text((cx, cy), text, size, ink)


def _full_screen(canvas: _Canvas, board: Board) -> None:
    if board.clock:
        canvas.text((WIDTH // 2, 132), board.clock, 128, WHITE, "bold")
        for index, line in enumerate(board.lines):
            canvas.text((WIDTH // 2, 236 + index * 40), line, 34, GRAY)
        return
    lines = board.lines
    top = HEIGHT // 2 - (len(lines) - 1) * 44
    for index, line in enumerate(lines):
        canvas.text((WIDTH // 2, top + index * 88), line, 76, WHITE, "bold")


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
