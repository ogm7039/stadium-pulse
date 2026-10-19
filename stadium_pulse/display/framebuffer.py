"""A fixed-size RGB pixel buffer: the single source of truth for what the
matrix shows. Both the browser simulator and the physical driver consume it."""

from __future__ import annotations

WIDTH = 64
HEIGHT = 32

RGB = tuple[int, int, int]

BLACK: RGB = (0, 0, 0)
WHITE: RGB = (255, 255, 255)
GRAY: RGB = (110, 110, 110)
DIM: RGB = (45, 45, 45)
RED: RGB = (255, 30, 30)
AMBER: RGB = (255, 160, 0)
YELLOW: RGB = (255, 220, 0)
GREEN: RGB = (0, 200, 60)
FIELD_GREEN: RGB = (0, 60, 15)


def parse_hex(color: str) -> RGB:
    value = color.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def luminance(c: RGB) -> float:
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def distance(a: RGB, b: RGB) -> float:
    return sum((x - y) ** 2 for x, y in zip(a, b, strict=True)) ** 0.5


def readable(primary: str | None, secondary: str | None, fallback: RGB = WHITE) -> RGB:
    """Use the primary colour (secondary if primary is ~black), lifting dark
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


def scale(c: RGB, factor: float) -> RGB:
    return (int(c[0] * factor), int(c[1] * factor), int(c[2] * factor))


class FrameBuffer:
    """64x32 RGB. Drawing outside the panel is silently clipped."""

    __slots__ = ("width", "height", "_px")

    def __init__(self, width: int = WIDTH, height: int = HEIGHT) -> None:
        self.width = width
        self.height = height
        self._px = bytearray(width * height * 3)

    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    def set(self, x: int, y: int, color: RGB) -> None:
        if self.in_bounds(x, y):
            i = (y * self.width + x) * 3
            self._px[i:i + 3] = bytes(color)

    def get(self, x: int, y: int) -> RGB:
        if not self.in_bounds(x, y):
            raise IndexError(f"({x}, {y}) outside {self.width}x{self.height}")
        i = (y * self.width + x) * 3
        return self._px[i], self._px[i + 1], self._px[i + 2]

    def fill_rect(self, x: int, y: int, w: int, h: int, color: RGB) -> None:
        for yy in range(max(0, y), min(self.height, y + h)):
            for xx in range(max(0, x), min(self.width, x + w)):
                self.set(xx, yy, color)

    def clear(self, color: RGB = BLACK) -> None:
        self._px[:] = bytes(color) * (self.width * self.height)

    def lit_pixels(self) -> list[tuple[int, int]]:
        return [(x, y) for y in range(self.height) for x in range(self.width)
                if self.get(x, y) != BLACK]

    def dimmed(self, brightness: float) -> FrameBuffer:
        out = FrameBuffer(self.width, self.height)
        out._px[:] = bytes(int(v * brightness) for v in self._px)
        return out

    def to_bytes(self) -> bytes:
        return bytes(self._px)
