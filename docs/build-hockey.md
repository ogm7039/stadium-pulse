# Building the hockey board, step by step

This guide takes you from a pile of parts to a working hockey scoreboard: the 720×720
screen showing the score, and two red goal lights that go off when a team scores. The
lights are **soldered**.

Work through the parts in order. Each one ends with a **✅ Done when** check. If it
doesn't pass, stop there and ask Claude (see [Stuck?](#stuck) at the bottom).

| Part | What you do | Time | Ready? |
|---|---|---|---|
| 1 | Test the screen | 15 min | ✅ |
| 2 | Set up the Pi's SD card | 20 min | ✅ |
| 3 | Make the power wires, power up the Pi, log in | 30 min | ✅ |
| 4 | Install Stadium Pulse on the Pi | 30 min | ✅ |
| 5 | Solder and test the two goal lights | 1 hr | ✅ |
| 6 | Connect the screen to the Pi | | ⏳ software not written yet |
| 7 | Real games, real goal lights | | ⏳ software not written yet |

Parts 6 and 7 need code that doesn't exist yet: a program for the screen's Qualia
board, and the piece that lets Stadium Pulse drive the lights. Claude will write those
while you work on Parts 1–5.

---

## Before you start

### Parts for this board

From your order:

- 1 × square 720×720 screen (Adafruit #5795)
- 1 × Qualia ESP32-S3 board (Adafruit #5800)
- 1 × Raspberry Pi Zero 2 WH
- 1 × microSD card
- 1 × micro-USB to USB-C cable (Pi to Qualia)
- 2 × 5 mm addressable LEDs (PL9823)
- 1 × 330 Ω resistor (orange-orange-brown stripes)
- 1 × 5 V 4 A power supply
- 1 × barrel-jack screw-terminal adapter
- **Female-female** jumper wires (you'll cut some in half)
- 22 AWG hook-up wire, ideally in **red, black and one other colour**
- Heat-shrink tubing

### Tools

- Soldering iron, stand and solder
- Wire strippers and flush cutters
- A way to shrink the tubing: a heat gun, or carefully the side (not the tip) of the
  iron. A hair dryer usually isn't hot enough.
- Small screwdriver, for the screw terminal
- Helping hands or tape, to hold things while you solder
- A multimeter, if you have one (optional, for checking your work)

### Other things you need

- Your Mac, on the same WiFi network the board will use.
- A **USB-C cable that carries data**, Mac to Qualia. The cable that came with a Mac
  charger works.
- **A USB SD card reader**, if your Mac has no SD card slot.
- Your WiFi name and password. The Pi Zero 2 W only uses **2.4 GHz WiFi**. Most home
  routers offer it, often under the same name as the 5 GHz network.

### Golden rules

1. **Unplug the power supply before you touch any wire,** and before soldering anything.
   Plug it back in only after you've double-checked.
2. **5 V only ever goes to two places:** the Pi's **pin 2**, and the LEDs' **+5V**
   legs. The Pi's other pins run at 3.3 V, and 5 V on them can kill the Pi instantly.
3. **Never solder onto the Pi or the Qualia.** Wires reach the Pi through jumper plugs
   that push onto its pins.
4. **Power the Pi one way at a time:** either through its pins from the power supply,
   or through its micro-USB **PWR** port. Never both.
5. **Be gentle with the screen's ribbon cable.** Don't fold or crease it.

### Colour code for wires

Use the same colours everywhere. It makes mistakes much easier to spot.

| Colour | Means |
|---|---|
| **Red** | +5 V |
| **Black** | GND (ground) |
| **Any other colour** (e.g. yellow) | LED data |

### Soldering basics (read this if it's your first time)

- Work somewhere ventilated, and wash your hands afterwards (most solder contains lead).
- Wear glasses when clipping wires or legs: the bits fly.
- Heat the **joint** (the wire and the leg together) with the iron, then feed solder
  into the joint, not onto the iron. A good joint is shiny and smooth, and takes about
  2–3 seconds.
- **Tin first:** before joining two things, melt a little solder onto each bare end.
  Then hold them together and touch the iron to them.
- LEDs don't like long heat. If a joint isn't working after about 5 seconds, stop, let
  it cool, and try again.
- **Slide the heat shrink onto the wire *before* you solder.** Everyone forgets this at
  least once.
- Adafruit's illustrated guide is excellent:
  [Adafruit Guide to Excellent Soldering](https://learn.adafruit.com/adafruit-guide-excellent-soldering).

### Making a "Pi wire"

Several wires need to plug onto the Pi's pins. To make one, **cut a female-female jumper
wire in half**. Each half is a wire with a **plug** on one end that pushes onto a Pi
pin, and a cut end you strip about 5 mm and solder or clamp. These are called **Pi wires**
below. Jumper wire colours vary; if you can't match the colour code, wrap a bit of
coloured tape near each plug.

---

## Part 1 – Test the screen

This checks that the screen and the Qualia board work, before anything else is
involved. Your Mac powers the Qualia, so you don't need the power supply yet. **No
soldering in this part.**

1. **Connect the screen to the Qualia** (with nothing plugged into the Qualia):
   1. Find the 40-pin connector on the Qualia: a long, thin slot with a dark plastic
      flap.
   2. Gently lift the flap with a fingernail. It hinges up; it doesn't come off.
   3. Slide the screen's ribbon cable all the way in, **metal contacts facing down
      toward the board**. Adafruit: "Pin 1 should be furthest from the JST connector."
   4. Press the flap back down to lock the cable. Tug very gently: it should stay put.
2. **Download the screen test** to your Mac from Adafruit:
   [TL040HDS20ColorTest.UF2](https://cdn-learn.adafruit.com/assets/assets/000/125/077/original/TL040HDS20ColorTest.UF2?1697048038).
   It's made for exactly this screen.
3. **Plug the Qualia into your Mac** with the USB-C data cable.
4. **Put the Qualia in loading mode:** press its **Reset** button, wait about half a
   second, then press it again. The small status light turns **green**, and a drive
   called **TFT_S3BOOT** appears in Finder.
   - It can take a few tries to get the timing right.
   - If no drive appears, the cable is probably charge-only. Try another one.
5. **Drag `TL040HDS20ColorTest.UF2` onto the TFT_S3BOOT drive.** The drive disappears
   by itself when copying finishes, and the board restarts. If the Mac complains that
   the disk wasn't ejected properly, ignore it.
6. The screen should show the colour test. Adafruit warns that this old test "may be
   flickery" on 720×720 screens; that's the test program, not your screen.

> **Optional, later: a brighter screen.** The Qualia powers the screen's backlight
> at a safe 25 mA. Adafruit lists 50 mA as the maximum for this screen. To get there,
> bridge **only the jumper marked +25** on the front of the Qualia with a small blob of
> solder (with the Qualia unplugged). **Don't bridge +50 or +100:** they would push
> more current than this screen is rated for. Only do this if the screen looks too dim
> once it's in the frame.

**✅ Done when:** the screen shows colours. Unplug the Qualia from the Mac and set it
aside. It comes back in Part 6.

---

## Part 2 – Set up the Pi's SD card

1. On your Mac, install **Raspberry Pi Imager** from
   [raspberrypi.com/software](https://www.raspberrypi.com/software/).
2. Put the microSD card in your Mac (through the adapter or reader).
3. Open Raspberry Pi Imager and choose:
   - **Device:** Raspberry Pi Zero 2 W
   - **Operating system:** Raspberry Pi OS (other) → **Raspberry Pi OS Lite (64-bit)**.
     "Lite" means no desktop, which is what we want.
   - **Storage:** your microSD card. Double-check the size so you don't pick another
     drive.
4. When Imager offers to **customise settings**, say yes and fill in:

   | Setting | Value |
   |---|---|
   | Hostname | `pulse-hockey` |
   | Username | `owen` |
   | Password | choose one and write it down |
   | WiFi name and password | your 2.4 GHz network; country **US** |
   | Time zone | America/New_York (or yours) |
   | SSH | **On**, using a password |

   This guide uses `pulse-hockey` and `owen` in every command. If you pick something
   else, use your own values instead.
5. Write the card and wait for Imager to finish and verify. Then eject the card.

**✅ Done when:** Imager says the write finished successfully.

---

## Part 3 – Make the power wires, power up the Pi, log in

### 3a. The Pi's pins

The Pi's pins, seen from above, with the **SD card slot on the left** and the row of
pins along the **top edge**:

```
            board edge
  pin:   2    4    6    8   10   12   14   16   18   20  ...
         ●    ●    ●    ●    ●    ●    ●    ●    ●    ●
         ●    ●    ●    ●    ●    ●    ●    ●    ●    ●
  pin:   1    3    5    7    9   11   13   15   17   19  ...
  (SD card end)
```

- Pin 2 = **5V**, pin 6 = **GND (ground)**, pin 19 = **LED data** (used in Part 5).
- Pin 1 has a **square** solder pad on the underside of the board; the others are
  round. Use it to double-check you're counting from the right end.
- To compare against a picture, see [pinout.xyz](https://pinout.xyz).

### 3b. Make the two power wires

![Cut a jumper in half, strip 5 mm from each cut end, twist and tin](images/hockey-3b-power-wires.svg)

1. Make two **Pi wires** (one jumper cut in half): one **red**, one **black** if
   possible.
2. Strip about 5 mm from each cut end, twist the strands tight, and **tin** them with a
   little solder. A tinned end clamps firmly under a screw and won't fray.

### 3c. Connect the power

![Power supply into the screw-terminal adapter; red wire from + to Pi pin 2, black wire from − to Pi pin 6](images/hockey-3c-connect-power.svg)

Keep the supply **unplugged from the wall** until step 5.

1. Put the microSD card into the Pi (the slot on the short end, label side up).
2. Plug the power supply's barrel plug into the **screw-terminal adapter**. The adapter
   is marked **+** and **–**.
3. Loosen the screws, then:
   - push the **red** wire's tinned end into **+** and tighten
   - push the **black** wire's tinned end into **–** and tighten

   Tug each one gently; it shouldn't move.
4. Push the plugs onto the Pi:
   - **red → pin 2**
   - **black → pin 6**
5. Check both against the pin diagram once more. Then plug the supply into the wall.

> **Optional shortcut:** if you have a micro-USB phone charger, you can power the Pi
> through its **PWR** port for Parts 3–4 instead (the micro-USB port at the very corner
> of the board). Then leave the red and black wires **off** the Pi, so it isn't powered
> two ways at once.

The Pi's small green light flickers while it starts. **The first start takes a few
minutes**, because it sets itself up and joins your WiFi.

### 3d. Log in from your Mac

1. Open **Terminal** on your Mac: press ⌘-Space, type `Terminal`, press Enter.
2. Type this and press Enter:

   ```bash
   ssh owen@pulse-hockey.local
   ```

3. The first time, it asks *"Are you sure you want to continue connecting?"* Type `yes`.
4. Enter the Pi's password. **Nothing appears while you type**; that's normal.
5. The prompt changes to `owen@pulse-hockey:~ $`. You're now typing commands **on the
   Pi**.

If it says *"Could not resolve hostname"*, wait 2 more minutes and try again. The first
start is slow.

To leave the Pi, type `exit`. To shut it down safely before unplugging, type
`sudo poweroff` and wait about 20 seconds.

**✅ Done when:** you see `owen@pulse-hockey:~ $`.

---

## Part 4 – Install Stadium Pulse on the Pi

1. **Copy the code from your Mac to the Pi.** Open a **new** Terminal window or tab
   (⌘-T), so that it runs on your Mac, not the Pi. Then run:

   ```bash
   cd ~/stadium-pulse
   git archive HEAD | ssh owen@pulse-hockey.local "mkdir -p stadium-pulse && tar -x -C stadium-pulse"
   ```

   It asks for the Pi's password, then copies the code in a few seconds. Run the same
   two lines again whenever the code changes later.

2. **Run the installer.** Go back to the Terminal window that's logged in to the Pi and
   run:

   ```bash
   sudo ~/stadium-pulse/scripts/install_pi.sh hockey
   ```

   This takes a while on a Pi Zero (**10–30 minutes**), because it downloads and sets
   up everything. Leave it alone until it finishes.
   - Near the end it prints an **admin token**. Copy it somewhere safe; it's needed
     later to change settings from the web page.
   - This installer has never been run on a real Pi. If it stops with an error, copy
     everything it printed and send it to Claude.

3. **Open the scoreboard in your Mac's browser:**
   [http://pulse-hockey.local:8080](http://pulse-hockey.local:8080)

   It's the same simulator page you've seen on your Mac, but now running on the Pi. It
   uses practice (mock) games for now.

4. **Optional: switch to real NHL games.** On the Pi, run:

   ```bash
   sudo nano /opt/stadium-pulse/config/device.yaml
   ```

   Under `sports:`, change the NHL line from `provider: mock` to `provider: live`. Change
   `favorite_teams: [BOS]` to your team if you like. To save in nano: press Ctrl-O, then
   Enter, then Ctrl-X. Then restart the app:

   ```bash
   sudo systemctl restart stadium-pulse
   ```

**✅ Done when:** the scoreboard page loads from `pulse-hockey.local:8080`.

---

## Part 5 – Solder and test the two goal lights

### 5a. Turn on the Pi's LED output (one time only)

On the Pi, run these one at a time:

```bash
sudo raspi-config nonint do_spi 0
echo "core_freq=250" | sudo tee -a /boot/firmware/config.txt
sudo apt install -y python3-spidev
sudo poweroff
```

- The first line turns on the Pi's SPI output, which sends the data to the LEDs.
- The second fixes the Pi's internal clock speed so the LED timing stays steady.
- The third installs the small library the test uses.
- The last one shuts the Pi down safely. Wait about 20 seconds, then **unplug the
  power supply from the wall**. It stays unplugged until 5e.

### 5b. Find each LED's legs, *before* cutting anything

Each 5 mm LED has **4 legs**, and one side of its rim is **flat**. The legs' different
lengths are a clue to which is which, so **identify them before you trim them**.

The usual PL9823 order, starting from the flat side, is:

| Leg | Name |
|---|---|
| 1 (flat side) | **Data In** |
| 2 | **+5V** |
| 3 (usually the longest) | **GND** |
| 4 | **Data Out** |

> ⚠️ **Check this against the picture on your LED's Amazon listing or bag.** Makers
> don't all agree, and some sellers' diagrams are known to be wrong. If yours differs,
> follow yours. If you can't tell, ask Claude and send a photo of the listing's diagram.

Once you know which leg is which, **mark it**: a dot of marker on the base next to the
Data In leg is enough. Then gently **fan the four legs apart** a little, so they can't
touch each other once wires are soldered on.

### 5c. What you're building

The two LEDs form a **chain**: the Pi talks to LED 1, and LED 1 passes the signal on to
LED 2. Each LED gets three wires in (+5V, GND, data), and LED 1 sends three wires on to
LED 2.

```
 Screw terminal +  ── red ────────────────────── +5V ┐
 Screw terminal –  ── black ──────────────────── GND │  LED 1
 Pi pin 19 ── data Pi wire ──[330 Ω resistor]── Data In │
                                                      │
                    ┌──── red ─────── +5V (LED 1) ────┤
                    │ ┌── black ───── GND (LED 1) ────┤
                    │ │ ┌ yellow ──── Data Out (LED 1)┘
                    ▼ ▼ ▼
                  +5V GND Data In    LED 2     (LED 2's Data Out: not used)
```

So LED 1's **+5V** and **GND** legs each get **two** wires (one from the screw terminal,
one going on to LED 2). Twist each pair together before soldering.

**Wire lengths:** if you already know where the lights go in your frame, cut for that,
plus a little extra. Otherwise about 20 cm (8 in) each is fine for now. Keep the data
wire from the Pi to LED 1 fairly short, ideally under 15 cm (6 in). The signal is
weakest on that stretch.

### 5d. Solder it

Work on one leg at a time. For **every** joint: slide a short piece of heat shrink onto
the wire first, then tin, solder, let it cool, and slide the heat shrink over the joint
and shrink it. **Heat shrink on every leg** is what stops neighbouring legs from
touching.

**Prepare the wires:**

1. Make one **data Pi wire** (half a jumper, any colour but red or black).
2. Cut from the 22 AWG wire:
   - 1 red and 1 black for **screw terminal → LED 1**
   - 1 red, 1 black and 1 yellow for **LED 1 → LED 2**
3. Strip about 5 mm from every end, twist, and tin.

**LED 1:**

4. **Trim LED 1's legs** to about 1 cm (keep your Data In mark in view).
5. **Resistor onto Data In:** trim one leg of the resistor to about 1 cm. Lay it
   alongside LED 1's **Data In** leg so they overlap, and solder them together.
6. **Data wire onto the resistor:** trim the resistor's other leg to about 1 cm and
   solder the **data Pi wire's** cut end to it. Cover the resistor and both joints with
   one longer piece of heat shrink.
7. **+5V leg:** twist the two **red** wires (terminal and to-LED-2) together and
   solder them to LED 1's **+5V** leg.
8. **GND leg:** twist the two **black** wires together and solder them to LED 1's
   **GND** leg.
9. **Data Out leg:** solder the **yellow** wire to LED 1's **Data Out** leg.

**LED 2:**

10. Trim LED 2's legs to about 1 cm.
11. Solder the other end of the **red** wire from LED 1 to LED 2's **+5V** leg.
12. Black from LED 1 → LED 2's **GND** leg.
13. Yellow from LED 1 → LED 2's **Data In** leg.
14. **LED 2's Data Out leg** isn't used: clip it very short and cover it with heat shrink.

**Finish:** slide a larger piece of heat shrink over each LED's legs, if you have one,
to hold everything together and stop wires from flexing at the joints.

### 5e. Check, connect, power up

**Check before power:**

- Look closely at each LED: no bare metal from one leg touching another, and no solder
  blobs bridging legs.
- Give every wire a gentle tug. Nothing should move at the joints.
- If you have a multimeter, set it to the continuity (beep) setting and touch LED 1's
  **+5V** and **GND** legs. It should **not** beep. A beep means a short circuit: find
  and fix it before going on.

**Connect** (supply still unplugged):

1. Loosen the screw terminal's **+** screw. Push in the **red wire from LED 1** next to
   the Pi's red power wire, so both are under the same screw. Tighten.
2. Same for **–**: LED 1's **black** wire goes in next to the Pi's black wire.
3. Push the **data Pi wire's** plug onto **pin 19**.
4. Check against the diagram in 5c. Then plug the supply into the wall and wait about a
   minute for the Pi to start.

### 5f. Run the test

Log in again from your Mac (`ssh owen@pulse-hockey.local`), then run:

```bash
python3 ~/stadium-pulse/scripts/led_test.py
```

It prints what you should see at each step:

1. Both LEDs **red**, then **green**, then **blue**.
2. LED 1 white on its own, then LED 2 white on its own.
3. A 5-second **red goal strobe** on both.

| What you see | What it means |
|---|---|
| Everything matches | 🎉 Done. |
| Red and green are swapped | Run it again with `--order GRB` and tell Claude which order was right. |
| Only LED 1 works | Check the yellow wire and LED 2's joints. |
| Nothing lights at all | Unplug the power. Check the leg names match your LED's diagram, the pin 19 plug, and the resistor joints. |
| Random flicker or wrong colours | First reflow (re-melt) any dull-looking joints. If it continues, tell Claude: there's a known fix (a diode trick) that needs no new parts. |

Press Ctrl-C to stop the test early; it switches the LEDs off.

**✅ Done when:** the test runs exactly as described. Tell Claude how it went, including
whether the `--order GRB` fix was needed.

---

## Part 6 – Connect the screen to the Pi ⏳

*Not ready yet.* Claude will write:

- **A program for the Qualia** that receives each scoreboard picture from the Pi over
  USB and shows it. You'll load it the same way as the colour test in Part 1: double-tap
  Reset, then drag a file onto TFT_S3BOOT.
- **A Stadium Pulse setting** (`display.backend`) that sends pictures to the Qualia
  instead of the browser.

The hardware step will be: plug the **micro-USB to USB-C cable** into the Pi's **USB**
port (the middle micro-USB port, *not* the corner **PWR** one) and the Qualia. The Qualia
then gets its power from the Pi. No soldering.

## Part 7 – Real games, real goal lights ⏳

*Not ready yet.* Claude will add the LED output to Stadium Pulse (`lighting.backend`),
using what Part 5 taught us about your LEDs. After that, the board runs by itself after
every power-up: real NHL scores on the screen, and the goal lights fire when a team
scores.

Later stages, not covered here: putting it in the frame, diffusers over the LEDs, and
the football and baseball boards.

---

## Stuck?

Send Claude:

1. **Which part and step** you're on.
2. **What you expected** and **what happened**.
3. Anything **Terminal printed** (copy and paste the text).
4. A **photo** of the wiring or joints, if it's a wiring or soldering problem.

| Problem | Try this |
|---|---|
| No TFT_S3BOOT drive (Part 1) | Use a different USB-C cable (many are charge-only), and practise the double-tap timing. |
| `ssh: Could not resolve hostname` | Wait a couple of minutes after power-up. Check the WiFi is 2.4 GHz and the name and password in Part 2 were right. You can re-flash the card. |
| `Permission denied` when logging in | Check the password. The username is the one set in Part 2. |
| The Pi keeps restarting, or the green light goes dark | A power wire may be loose. Unplug, then check the screw terminal and the plugs on pins 2 and 6. |
| A solder joint is dull, lumpy or cracked | Reheat it with the iron until it flows and turns shiny. Add a tiny bit of fresh solder if needed. |
| Something gets hot | **Unplug the power immediately**, then look for a short: legs touching, or 5 V going somewhere it shouldn't. |
