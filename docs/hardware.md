# Hardware plan and integration points

> **Status:** none of the physical drivers are implemented yet. Selecting a
> hardware backend in the config fails at startup with a clear error. Nothing below
> has been tested on a real Pi.

## Recommended parts (cost-focused)

| Part | Notes |
|------|-------|
| **Raspberry Pi Zero 2 W** | Cheapest Pi with Wi-Fi that handles the HUB75 matrix library. A Pi 3B+/4 also works. |
| **Adafruit RGB Matrix Bonnet** (#3211) | Connects the Pi to the HUB75 panel and supplies its power. |
| **64×32 RGB LED matrix** (e.g. Adafruit #2279) | The display. |
| **5 V 4 A+ power supply** | The panel draws a lot of current at full white. |
| **ESP32 dev board** (football/baseball strips) | Drives the WS2812 strips (see below). |

**Pi 5 caveat:** the hzeller `rpi-rgb-led-matrix` library does not support the Pi 5's
RP1 chip. A Pi 5 would need Adafruit's *Piomatter* library instead. Both fit behind
the same `DisplaySink` interface.

## Display: `DisplaySink`

[`stadium_pulse/display/base.py`](../stadium_pulse/display/base.py)

The renderer builds a complete 64×32 `FrameBuffer` (plain RGB bytes). A sink only has to
copy that frame onto the hardware:

- `SimulatorSink`: sends frames to the browser. Implemented.
- `RgbMatrixSink` ([`display/rgb_matrix.py`](../stadium_pulse/display/rgb_matrix.py)): placeholder.
  The plan is `RGBMatrix(options)` with `hardware_mapping="adafruit-hat"`, `rows=32`,
  `cols=64`, then `SetPixel` into an offscreen canvas and `SwapOnVSync`.
  The `rgbmatrix` import must stay inside that module.

Things to check on hardware: refresh flicker (`gpio_slowdown` on a Zero 2 W),
brightness, and whether the service must run as root (the library needs it).
On-board audio must be disabled.

## Lighting: `LightingOutput`

[`stadium_pulse/lighting/base.py`](../stadium_pulse/lighting/base.py)

The sport behavior (a *director*) produces a `LightingFrame`: named on/off lamps plus
RGB strips. An output only has to display that frame.

| Edition | Channels |
|---------|----------|
| Hockey | `goal_away`, `goal_home` (lamps) |
| Football | `field` strip (end zone + 100 + end zone LEDs) |
| Baseball | `base_first`, `base_second`, `base_third` (lamps), `home_run` strip |

Planned outputs:

- **`gpio`**: lamps on spare GPIO pins through a relay or MOSFET board
  (`gpiozero.OutputDevice`). Hockey goal lamps and baseball base lamps fit here.
  Check which pins the matrix bonnet leaves free.
- **`serial`** (recommended for strips): an ESP32 over USB serial receiving
  `LightingFrame.to_json()` lines and driving the WS2812 strips (and optionally the lamps).
  Driving WS2812 strips straight from the Pi is likely to clash with the matrix driver,
  which uses the same PWM/timing hardware.

## Things that must be validated on the Pi

- systemd start-up on boot, restart after a crash, and clean shutdown (display cleared, lights off).
- CPU usage of the 10 fps output loop on a Zero 2 W. It only redraws on change, but measure it.
- GPIO behavior (macOS development tells us nothing about it).
