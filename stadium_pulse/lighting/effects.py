"""Strip animations shared by the directors. Pure functions of elapsed time."""

from __future__ import annotations

import colorsys
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from stadium_pulse.display.framebuffer import BLACK, RGB, scale

Kind = Literal["chase", "flash", "rainbow"]


@dataclass(frozen=True)
class StripEffect:
    kind: Kind
    color: RGB
    started: datetime
    duration: float

    def active(self, now: datetime) -> bool:
        return now - self.started < timedelta(seconds=self.duration)

    def render(self, length: int, now: datetime) -> tuple[RGB, ...]:
        t = (now - self.started).total_seconds()
        if self.kind == "flash":
            on = int(t / 0.25) % 2 == 0
            return (self.color if on else BLACK,) * length
        if self.kind == "chase":
            offset = int(t * 40)
            return tuple(self.color if (i - offset) % 8 < 3 else scale(self.color, 0.1)
                         for i in range(length))
        offset = t * 0.5
        return tuple(
            tuple(int(v * 255) for v in colorsys.hsv_to_rgb((i / max(1, length) + offset) % 1, 1, 1))
            for i in range(length)
        )  # type: ignore[return-value]
