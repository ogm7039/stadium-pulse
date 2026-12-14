"""Display abstraction: a sink for frames, plus the controller that feeds it.

The screen is a calm scoreboard: it never flashes or celebrates (the LEDs do
that). A frame is rendered only when what it would show changes, which keeps
a Pi Zero idle between score updates. Rendering runs in a worker thread: it can
take a second or more on a Pi Zero W, and the event loop (polling, the score
light) must keep going meanwhile.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Hashable
from datetime import datetime, timedelta
from typing import Protocol

from PIL import Image, ImageEnhance

from stadium_pulse.core.clock import Clock
from stadium_pulse.core.orchestrator import GameView
from stadium_pulse.display.board import Board, Notice, RenderSettings, build_board
from stadium_pulse.display.render import LogoLookup, render_board
from stadium_pulse.display.theme import BLACK, HEIGHT, WIDTH

log = logging.getLogger(__name__)


class DisplayError(Exception):
    pass


class DisplaySink(Protocol):
    """Where frames go: the browser simulator or the HDMI screen."""

    name: str

    async def show(self, frame: Image.Image) -> None:
        """Present a complete 720x720 RGB frame. Raise DisplayError on failure."""
        ...

    async def close(self) -> None: ...


def blank_frame() -> Image.Image:
    return Image.new("RGB", (WIDTH, HEIGHT), BLACK)


class DisplayController:
    """Implements "show the game / show a message / clear" on top of any sink."""

    def __init__(
        self,
        sink: DisplaySink,
        clock: Clock,
        settings: Callable[[], RenderSettings],
        brightness: Callable[[], int],
        logos: LogoLookup | None = None,
        logos_version: Callable[[], Hashable] = lambda: None,
        notice: Callable[[], Notice | None] = lambda: None,
    ) -> None:
        self._sink = sink
        self._clock = clock
        self._settings = settings
        self._brightness = brightness
        self._logos = logos
        self._logos_version = logos_version
        self._notice = notice  # e.g. WiFi setup instructions; wins over the game
        self._view: GameView | None = None
        self._message: tuple[list[str], datetime] | None = None
        self._last_key: Hashable | None = None
        self.last_error: str | None = None

    @property
    def sink(self) -> DisplaySink:
        return self._sink

    def set_view(self, view: GameView) -> None:
        self._view = view

    def show_message(self, lines: list[str], seconds: float = 5.0) -> None:
        self._message = (lines, self._clock.now() + timedelta(seconds=seconds))

    def clear_message(self) -> None:
        self._message = None

    def _state(self) -> tuple[Hashable, Callable[[], Image.Image]]:
        now = self._clock.now()
        if self._message and now >= self._message[1]:
            self._message = None
        notice = self._notice()
        board = Board(notice=notice) if notice else build_board(
            self._view, now, self._settings(), self._message[0] if self._message else None)
        brightness = self._brightness()

        def render() -> Image.Image:
            frame = render_board(board, self._logos)
            if brightness < 100:
                frame = ImageEnhance.Brightness(frame).enhance(brightness / 100)
            return frame

        return (board, brightness, self._logos_version()), render

    def compose(self) -> Image.Image:
        return self._state()[1]()

    async def tick(self) -> None:
        key, render = self._state()
        if key == self._last_key:
            return
        try:
            await self._sink.show(await asyncio.to_thread(render))
            self._last_key = key
            self.last_error = None
        except DisplayError as exc:
            if self.last_error != str(exc):
                log.error("display %s failed: %s", self._sink.name, exc)
            self.last_error = str(exc)

    async def clear(self) -> None:
        try:
            await self._sink.show(blank_frame())
        except DisplayError as exc:
            log.error("could not clear display: %s", exc)
        self._last_key = None
