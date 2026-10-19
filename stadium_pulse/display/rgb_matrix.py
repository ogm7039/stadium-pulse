"""Physical 64x32 HUB75 panel driver -- NOT IMPLEMENTED YET.

Planned integration (to be validated on real hardware):

* Pi Zero 2 W / Pi 3 / Pi 4 + Adafruit RGB Matrix Bonnet:
  hzeller/rpi-rgb-led-matrix Python bindings (``rgbmatrix`` module),
  ``hardware_mapping="adafruit-hat"`` (or ``"adafruit-hat-pwm"`` with the
  GPIO4-GPIO18 solder jumper), ``rows=32, cols=64``.
* Pi 5: the hzeller library does not support the Pi 5's RP1 chip; use
  Adafruit's ``Piomatter`` instead.

Implementation sketch for ``show``: copy ``frame.get(x, y)`` into an offscreen
canvas with ``SetPixel`` and present with ``SwapOnVSync``. The library needs
root (or the right capabilities) and conflicts with on-board audio.

The ``rgbmatrix`` import must stay inside this module so the rest of the
application imports and runs on machines without it.
"""

from __future__ import annotations

from stadium_pulse.display.base import DisplayError
from stadium_pulse.display.framebuffer import FrameBuffer


class RgbMatrixSink:
    name = "rgb_matrix"

    def __init__(self) -> None:
        raise DisplayError(
            "the physical RGB matrix driver has not been implemented/validated yet; "
            "use display.backend: simulator"
        )

    async def show(self, frame: FrameBuffer) -> None:  # pragma: no cover
        raise NotImplementedError

    async def close(self) -> None:  # pragma: no cover
        raise NotImplementedError
