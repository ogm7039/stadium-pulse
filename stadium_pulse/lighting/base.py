"""Lighting abstraction.

Two layers keep game behaviour separate from hardware:

* a **director** turns game views and events into a ``LightingFrame``: which
  lamps are on (today one: the red score light, see ``score_light.py``);
* an **output** (the web simulator, the LED on the Pi) only knows how to show a
  frame on specific hardware.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, Protocol

from stadium_pulse.core.clock import Clock
from stadium_pulse.core.events import Event
from stadium_pulse.core.orchestrator import GameView

log = logging.getLogger(__name__)


class LightingError(Exception):
    pass


@dataclass(frozen=True)
class ChannelSpec:
    name: str
    kind: Literal["lamp"]
    label: str


@dataclass(frozen=True)
class LightingFrame:
    lamps: Mapping[str, bool] = field(default_factory=dict)

    def to_json(self) -> dict[str, object]:
        return {"lamps": dict(self.lamps)}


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
        off = LightingFrame(lamps={c.name: False for c in self.director.channels})
        try:
            await self.output.write(off)
        except LightingError as exc:
            log.error("could not switch lights off: %s", exc)
        self._last = off
