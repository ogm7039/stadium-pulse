# Hardware plan and integration points

> **Status:** the HDMI display output is written but untested on hardware; the lighting
> drivers are not implemented (selecting them fails at startup with a clear error).
> Nothing below has been tested on a real Pi.

## Recommended parts (cost-focused)

| Part | Notes |
|------|-------|
| **Raspberry Pi Zero W V1.1** (what was bought) | ARMv6, single core: needs 32-bit Raspberry Pi OS Lite. A Zero 2 W would be faster. |
| **720×720 square LCD**, Adafruit #5795, with a Qualia ESP32-S3 (#5800) | RGB-666 TTL panel, not HDMI. Proposed: the Pi renders, the Qualia shows the frames (firmware not written). |
| **5 V micro-USB supply**, 2.5 A | Powers the Pi; the LED runs off the Pi's 5 V pin. |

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

Every box is the same: **one red light** (a PL9823 addressable LED, data on GPIO10 /
pin 19, power from pins 2 and 6; wiring in [build-hockey.md](build-hockey.md)).
The director, [`lighting/score_light.py`](../stadium_pulse/lighting/score_light.py),
turns it on whenever the score of the game on screen goes up, if one of the favorite
teams is playing in it (any sport, either team scoring): three short flashes (0.3 s on, 0.3 s off), then on for 3 s, then off.
A score that goes down (a goal called back) leaves it dark. It produces a
`LightingFrame` with one lamp, `score`; an output only has to show it.

| `lighting.backend` | Output |
|---|---|
| `simulator` | the virtual light in the web UI. Implemented. |
| `spi` | the real LED over SPI (`/dev/spidev0.0`). **Placeholder**: it fails at startup with "not implemented". [`scripts/led_test.py`](../scripts/led_test.py) shows the byte encoding it will use. |

## Things that must be validated on the Pi

- systemd start-up on boot, restart after a crash, and clean shutdown (display cleared, lights off).
- Render time on the Pi Zero W (estimated 1–2 s per frame, 42 ms on the dev Mac). Rendering runs in a thread and the light has its own 50 ms loop, so a slow redraw shouldn't delay the flashes; measure it.
- SPI LED timing (macOS development tells us nothing about it).
