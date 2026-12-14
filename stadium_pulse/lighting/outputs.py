"""Lighting output backends."""

from __future__ import annotations

from collections.abc import Callable

from stadium_pulse.lighting.base import LightingError, LightingFrame

FrameListener = Callable[[LightingFrame], None]


class SimulatedLightingOutput:
    """Keeps the latest frame so the web UI can draw the virtual light."""

    name = "simulator"

    def __init__(self) -> None:
        self.latest = LightingFrame()
        self._listeners: list[FrameListener] = []

    def add_listener(self, listener: FrameListener) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    async def write(self, frame: LightingFrame) -> None:
        self.latest = frame
        for listener in list(self._listeners):
            listener(frame)

    async def close(self) -> None:
        self._listeners.clear()


class SpiLightingOutput:
    """NOT IMPLEMENTED. The red LED (PL9823/WS2812) on the Pi's SPI data pin.

    Plan: the same bit encoding as ``scripts/led_test.py`` (spidev at 6.25 MHz,
    one SPI byte per LED bit), red when the score lamp is on, off otherwise.
    """

    name = "spi"

    def __init__(self) -> None:
        raise LightingError("the SPI LED output is not implemented yet; use lighting.backend: simulator")

    async def write(self, frame: LightingFrame) -> None:  # pragma: no cover
        raise NotImplementedError

    async def close(self) -> None:  # pragma: no cover
        raise NotImplementedError
