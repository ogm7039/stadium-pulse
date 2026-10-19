"""Display sink for development: keeps the latest frame for the web UI."""

from __future__ import annotations

from collections.abc import Callable

from stadium_pulse.display.framebuffer import FrameBuffer

FrameListener = Callable[[bytes], None]


class SimulatorSink:
    name = "simulator"

    def __init__(self) -> None:
        self.latest: bytes = FrameBuffer().to_bytes()
        self._listeners: list[FrameListener] = []

    def add_listener(self, listener: FrameListener) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    async def show(self, frame: FrameBuffer) -> None:
        self.latest = frame.to_bytes()
        for listener in list(self._listeners):
            listener(self.latest)

    async def close(self) -> None:
        self._listeners.clear()
