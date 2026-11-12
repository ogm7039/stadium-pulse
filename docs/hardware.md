# Hardware plan and integration points

> **Status:** the HDMI display output is written but untested on hardware; the lighting
> drivers are not implemented (selecting them fails at startup with a clear error).
> Nothing below has been tested on a real Pi.

## Recommended parts (cost-focused)

| Part | Notes |
|------|-------|
| **Raspberry Pi Zero 2 W** | Cheapest Pi with Wi-Fi; has a mini-HDMI port. A Pi 3B+/4/5 also works. |
| **720×720 square LCD** (model to be recorded here once it arrives) | The display. The 320×960 bar originally planned was out of stock. |
| **Mini-HDMI to (mini-)HDMI cable** | Match the controller board's connector. |
| **5 V supply** for the Pi, the screen and the lamps/strips | Size it for the LED strips at full white. |
| **ESP32 dev board** (football/baseball strips) | Optional; see Lighting below. |

The display moved from a 64×32 HUB75 LED matrix to an LCD in Oct 2026 (it fits the
owner's frame); the 960×320 bar planned first was out of stock, so the screen is a
720×720 square (Nov 2026). With an LCD there is no matrix bonnet, no hzeller library and
no Pi 5 restriction.

## Display: `DisplaySink`

[`stadium_pulse/display/base.py`](../stadium_pulse/display/base.py)

The renderer draws a complete 720×720 RGB image (Pillow) and redraws only when what
it shows changes. A sink only has to put that image on a screen:

- `SimulatorSink`: sends PNG frames to the browser. Implemented.
- `HdmiSink` ([`display/hdmi.py`](../stadium_pulse/display/hdmi.py), `display.backend: hdmi`):
  full screen through pygame/SDL. On a Pi without a desktop, SDL uses its kmsdrm driver.
  On a desktop it opens a window, which is handy for testing. A square panel needs no
  rotation (`display.rotation: auto`); set 0/90/180/270 if the picture comes out
  sideways or upside down for the mounting. Checked offscreen on macOS; **not yet run
  on a Pi or the panel**.

Things to check on hardware:

- **How does the panel connect, and does it come up at 720×720 on its own?** Square
  720×720 panels exist with HDMI and with DSI (ribbon) connections; DSI ones need a
  `dtoverlay=` line in `/boot/firmware/config.txt` from the maker, and HDMI ones may
  need a custom mode (`hdmi_timings=` or a `video=HDMI-A-1:720x720@60` kernel
  argument). Either way pygame's kmsdrm output works the same. Check what the seller
  provides. The Pi Zero 2 W has no DSI connector, so a DSI panel would need a Pi 3/4/5.
- Whether pygame's kmsdrm driver works as the service user (the unit grants the `video`
  and `render` groups), and that the console cursor and login prompt stay hidden. Use
  64-bit Raspberry Pi OS Lite, which pygame ships ready-made wheels for.
- Backlight brightness: software `brightness` only darkens the image, so the panel's
  own control (if any) is the better way to dim it.
- CPU use of a redraw on a Zero 2 W (expected well under a second; redraws happen at
  most every few seconds).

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

- **`gpio`**: lamps on GPIO pins through a relay or MOSFET board
  (`gpiozero.OutputDevice`). Hockey goal lamps and baseball base lamps fit here. With the
  HDMI screen, every GPIO pin is free.
- **`serial`**: an ESP32 over USB serial receiving `LightingFrame.to_json()` lines and
  driving the WS2812 strips (and optionally the lamps). This was the plan because the
  HUB75 matrix driver clashed with WS2812 timing. With the HDMI screen that clash is gone,
  so driving the strips straight from the Pi (SPI or PWM, e.g. `rpi_ws281x`) is worth
  reconsidering. It is cheaper but untested.

## Things that must be validated on the Pi

- systemd start-up on boot, restart after a crash, and clean shutdown (display cleared, lights off).
- CPU usage of the output loop on a Zero 2 W. It checks 10 times a second but only redraws on change; measure it.
- GPIO behavior (macOS development tells us nothing about it).
