"""Lighting output backends."""

from __future__ import annotations

from collections.abc import Callable

from stadium_pulse.lighting.base import LightingError, LightingFrame

FrameListener = Callable[[LightingFrame], None]


class SimulatedLightingOutput:
    """Keeps the latest frame so the web UI can draw virtual lamps/strips."""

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


class GpioLightingOutput:
    """NOT IMPLEMENTED. Lamps on Pi GPIO pins via relays/MOSFETs.

    Plan: map lamp channel names to BCM pins in config and drive them with
    ``gpiozero.OutputDevice`` (works on Pi 5 via lgpio). The HUB75 matrix
    bonnet occupies most GPIO pins; check the free pins for the bonnet in use.
    Addressable strips (WS2812) on the same Pi are likely to conflict with
    the matrix driver's timing hardware -- prefer the serial/ESP32 output.
    """

    name = "gpio"

    def __init__(self) -> None:
        raise LightingError("GPIO lighting output is not implemented yet; use lighting.backend: simulator")

    async def write(self, frame: LightingFrame) -> None:  # pragma: no cover
        raise NotImplementedError

    async def close(self) -> None:  # pragma: no cover
        raise NotImplementedError


class SerialLightingOutput:
    """NOT IMPLEMENTED. Sends frames to a microcontroller (e.g. ESP32) over USB serial.

    Plan: newline-delimited JSON (``LightingFrame.to_json()``) at 115200 baud,
    only sent on change; the ESP32 drives the WS2812 strips and lamp relays.
    """

    name = "serial"

    def __init__(self) -> None:
        raise LightingError("serial lighting output is not implemented yet; use lighting.backend: simulator")

    async def write(self, frame: LightingFrame) -> None:  # pragma: no cover
        raise NotImplementedError

    async def close(self) -> None:  # pragma: no cover
        raise NotImplementedError
