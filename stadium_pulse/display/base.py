"""Display abstraction: a sink for frames, plus the controller that feeds it."""

from __future__ import annotations

import logging
from collections import deque
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Protocol

from stadium_pulse.core.clock import Clock
from stadium_pulse.core.events import Event
from stadium_pulse.core.orchestrator import GameView
from stadium_pulse.display.celebrations import Celebration, celebration_for
from stadium_pulse.display.framebuffer import FrameBuffer
from stadium_pulse.display.layouts.common import RenderSettings
from stadium_pulse.display.renderer import render_view

log = logging.getLogger(__name__)


class DisplayError(Exception):
    pass


class DisplaySink(Protocol):
    """Where frames go: the browser simulator or a physical panel."""

    name: str

    async def show(self, frame: FrameBuffer) -> None:
        """Present a complete frame. Raise DisplayError on hardware failure."""
        ...

    async def close(self) -> None: ...


class DisplayController:
    """Implements "render game / show message / clear" on top of any sink."""

    def __init__(
        self,
        sink: DisplaySink,
        clock: Clock,
        settings: Callable[[], RenderSettings],
        brightness: Callable[[], int],
        celebration_seconds: Callable[[], float],
    ) -> None:
        self._sink = sink
        self._clock = clock
        self._settings = settings
        self._brightness = brightness
        self._celebration_seconds = celebration_seconds
        self._view: GameView | None = None
        self._queue: deque[Celebration] = deque(maxlen=4)
        self._current: Celebration | None = None
        self._message: tuple[list[str], datetime] | None = None
        self._last_bytes: bytes | None = None
        self.last_error: str | None = None

    @property
    def sink(self) -> DisplaySink:
        return self._sink

    def set_view(self, view: GameView) -> None:
        if self._view is not None and view.ref != self._view.ref:
            self._queue.clear()
            self._current = None
        self._view = view

    def on_event(self, event: Event) -> None:
        view = self._view
        if view is None or view.game is None or view.ref is None:
            return
        if (event.sport, event.game_id) != (view.ref.sport, view.ref.game_id):
            return
        celebration = celebration_for(event, view.game, self._clock.now(),
                                      self._celebration_seconds())
        if celebration is not None:
            self._queue.append(celebration)

    def show_message(self, lines: list[str], seconds: float = 5.0) -> None:
        self._message = (lines, self._clock.now() + timedelta(seconds=seconds))

    def clear_effects(self) -> None:
        self._queue.clear()
        self._current = None
        self._message = None

    def compose(self) -> FrameBuffer:
        now = self._clock.now()
        if self._message and now >= self._message[1]:
            self._message = None
        if self._current is None or not self._current.active(now):
            self._current = None
            if self._queue:
                # Start queued celebrations now, not when the event happened.
                nxt = self._queue.popleft()
                self._current = Celebration(nxt.lines, nxt.color, now, nxt.duration, nxt.caption)
        frame = render_view(self._view, now, self._settings(), self._current,
                            self._message[0] if self._message else None)
        return frame.dimmed(self._brightness() / 100)

    async def tick(self) -> None:
        frame = self.compose()
        data = frame.to_bytes()
        if data == self._last_bytes:
            return
        try:
            await self._sink.show(frame)
            self._last_bytes = data
            self.last_error = None
        except DisplayError as exc:
            if self.last_error != str(exc):
                log.error("display %s failed: %s", self._sink.name, exc)
            self.last_error = str(exc)

    async def clear(self) -> None:
        try:
            await self._sink.show(FrameBuffer())
        except DisplayError as exc:
            log.error("could not clear display: %s", exc)
        self._last_bytes = None
