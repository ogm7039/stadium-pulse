#!/usr/bin/env python3
"""First-light test for addressable LEDs (PL9823 / WS2812B) wired to a Pi.

Drives the LEDs from the Pi's SPI data pin (GPIO10 = physical pin 19) with
only the ``spidev`` module, so it works before Stadium Pulse is installed:

    sudo apt install -y python3-spidev
    python3 scripts/led_test.py                        # the hockey goal light
    python3 scripts/led_test.py --count 30 --order GRB # a WS2812B strip

SPI must be enabled and the core clock fixed in /boot/firmware/config.txt
(see docs/build-hockey.md, Part 5). NOT YET TESTED ON REAL HARDWARE.

How it works: at 6.25 MHz one SPI byte lasts 1.28 us, the length of one LED
bit. A "1" is sent as 11111000 (0.8 us high), a "0" as 11000000 (0.32 us
high), and a run of zero bytes (> 280 us low) latches the colours.
"""

from __future__ import annotations

import argparse
import sys
import time

SPI_HZ = 6_250_000
ONE, ZERO = 0b11111000, 0b11000000
LATCH = bytes(300)  # 300 x 1.28 us = 384 us low
MAX_LEDS = 150  # keeps a frame inside one 4 KB spidev transfer

Color = tuple[int, int, int]
RED, GREEN, BLUE, WHITE, OFF = (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255), (0, 0, 0)


def encode(colors: list[Color], order: str = "RGB", brightness: float = 1.0) -> bytes:
    """SPI bytes for one frame: a zero lead-in byte, the LED bits, then the latch."""
    out = bytearray(1)
    for color in colors:
        channels = dict(zip("RGB", color))
        for letter in order:
            value = round(channels[letter] * brightness)
            for bit in range(7, -1, -1):
                out.append(ONE if value >> bit & 1 else ZERO)
    return bytes(out) + LATCH


class Leds:
    def __init__(self, count: int, order: str, brightness: float) -> None:
        try:
            import spidev  # hardware library: imported here only
        except ImportError:
            sys.exit("spidev is missing: run  sudo apt install -y python3-spidev")
        self.count, self.order, self.brightness = count, order, brightness
        self._spi = spidev.SpiDev()
        try:
            self._spi.open(0, 0)
        except (FileNotFoundError, PermissionError) as exc:
            sys.exit(f"cannot open SPI ({exc}). Is SPI enabled? See Part 5 of docs/build-hockey.md")
        self._spi.max_speed_hz = SPI_HZ
        self._spi.mode = 0

    def show(self, colors: list[Color]) -> None:
        self._spi.writebytes2(encode(colors, self.order, self.brightness))

    def fill(self, color: Color) -> None:
        self.show([color] * self.count)

    def close(self) -> None:
        self.fill(OFF)
        self._spi.close()


def step(message: str, seconds: float = 3.0) -> None:
    print(message, flush=True)
    time.sleep(seconds)


def run(leds: Leds) -> None:
    for name, color in (("RED", RED), ("GREEN", GREEN), ("BLUE", BLUE)):
        leds.fill(color)
        step(f"Every LED should be {name}.")
    if leds.count == 1:
        leds.fill(WHITE)
        step("The LED should be WHITE.", 2.0)
    for i in range(leds.count if leds.count > 1 else 0):
        leds.show([WHITE if j == i else OFF for j in range(leds.count)])
        step(f"Only LED {i + 1} (counting from the Pi) should be WHITE.", 2.0)
    print("Goal! 5 seconds of red strobe.", flush=True)
    end = time.monotonic() + 5
    while time.monotonic() < end:
        leds.fill(RED)
        time.sleep(0.12)
        leds.fill(OFF)
        time.sleep(0.12)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--count", type=int, default=1, help="number of LEDs (default 1)")
    parser.add_argument("--order", default="RGB", choices=["RGB", "GRB"],
                        help="colour order: RGB for PL9823 5 mm LEDs (default), GRB for WS2812B strips")
    parser.add_argument("--brightness", type=int, default=30, help="percent, default 30")
    args = parser.parse_args()
    if not 1 <= args.count <= MAX_LEDS:
        parser.error(f"--count must be 1..{MAX_LEDS}")
    leds = Leds(args.count, args.order, max(0, min(100, args.brightness)) / 100)
    try:
        run(leds)
        print("Done. All LEDs off.")
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        leds.close()


if __name__ == "__main__":
    main()
