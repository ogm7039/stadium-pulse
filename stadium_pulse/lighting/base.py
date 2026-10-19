"""Lighting abstraction.

Two layers keep sport behaviour separate from hardware:

* a **director** (one per edition) turns game views and events into a
  ``LightingFrame`` -- which lamps are on, what colour each strip LED is;
* an **output** (simulator, GPIO, ESP32-over-serial, ...) only knows how to
  display a frame on specific hardware.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Generic, Literal, Protocol, TypeVar

from stadium_pulse.core.clock import Clock
from stadium_pulse.core.events import Event
from stadium_pulse.core.orchestrator import GameView
from stadium_pulse.display.framebuffer import RGB

log = logging.getLogger(__name__)

T = TypeVar("T")


class LightingError(Exception):
    pass


@dataclass(frozen=True)
class ChannelSpec:
    name: str
    kind: Literal["lamp", "strip"]
    label: str
    length: int = 1


@dataclass(frozen=True)
class LightingFrame:
    lamps: Mapping[str, bool] = field(default_factory=dict)
    strips: Mapping[str, tuple[RGB, ...]] = field(default_factory=dict)

    def to_json(self) -> dict[str, object]:
        return {
            "lamps": dict(self.lamps),
            "strips": {name: ["#%02x%02x%02x" % c for c in px] for name, px in self.strips.items()},
        }


class LightingOutput(Protocol):
    name: str

    async def write(self, frame: LightingFrame) -> None:
        """Show a frame. Raise LightingError if the controller fails."""
        ...

    async def close(self) -> None: ...


class LightingDirector(Protocol):
    channels: list[ChannelSpec]

    def on_view(self, view: GameView) -> None: ...

    def on_event(self, event: Event) -> None: ...

    def effects(self) -> list[str]:
        """Names accepted by :meth:`trigger`."""
        ...

    def trigger(self, effect: str) -> None:
        """Start a named effect manually. Raises ValueError for unknown names."""
        ...

    def reset(self) -> None:
        """Stop all effects."""
        ...

    def frame(self, now: datetime) -> LightingFrame: ...


class Held(Generic[T]):
    """Keeps the last known value for a while when a field goes missing."""

    def __init__(self, hold: timedelta) -> None:
        self._hold = hold
        self._value: T | None = None
        self._at: datetime | None = None

    def update(self, value: T | None, now: datetime) -> None:
        if value is not None:
            self._value, self._at = value, now

    def get(self, now: datetime) -> T | None:
        if self._at is None or now - self._at > self._hold:
            return None
        return self._value

    def clear(self) -> None:
        self._value = self._at = None


class LightingController:
    """Ticks a director and pushes changed frames to the output."""

    def __init__(self, director: LightingDirector, output: LightingOutput, clock: Clock) -> None:
        self.director = director
        self.output = output
        self._clock = clock
        self._last: LightingFrame | None = None
        self.last_error: str | None = None

    @property
    def latest(self) -> LightingFrame:
        return self._last or self.director.frame(self._clock.now())

    async def tick(self) -> None:
        frame = self.director.frame(self._clock.now())
        if frame == self._last:
            return
        try:
            await self.output.write(frame)
            self._last = frame
            self.last_error = None
        except LightingError as exc:
            if self.last_error != str(exc):
                log.error("lighting output %s failed: %s", self.output.name, exc)
            self.last_error = str(exc)

    async def all_off(self) -> None:
        self.director.reset()
        off = LightingFrame(
            lamps={c.name: False for c in self.director.channels if c.kind == "lamp"},
            strips={c.name: ((0, 0, 0),) * c.length
                    for c in self.director.channels if c.kind == "strip"},
        )
        try:
            await self.output.write(off)
        except LightingError as exc:
            log.error("could not switch lights off: %s", exc)
        self._last = off
