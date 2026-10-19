"""Display sink for development: keeps the latest frame (as PNG) for the web UI."""

from __future__ import annotations

import io
from collections.abc import Callable

from PIL import Image

from stadium_pulse.display.base import blank_frame

FrameListener = Callable[[bytes], None]


def to_png(frame: Image.Image) -> bytes:
    buffer = io.BytesIO()
    frame.save(buffer, format="PNG", optimize=False, compress_level=3)
    return buffer.getvalue()


class SimulatorSink:
    name = "simulator"

    def __init__(self) -> None:
        self.latest: bytes = to_png(blank_frame())
        self._listeners: list[FrameListener] = []

    def add_listener(self, listener: FrameListener) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    async def show(self, frame: Image.Image) -> None:
        self.latest = to_png(frame)
        for listener in list(self._listeners):
            listener(self.latest)

    async def close(self) -> None:
        self._listeners.clear()
