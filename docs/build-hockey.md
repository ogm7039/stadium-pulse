# Building the hockey board, step by step

This guide takes you from a pile of parts to a working hockey scoreboard: the 720×720
screen showing the score, and **one red goal light** that goes off when a goal is
scored. The whole board runs off **one micro-USB power cable**. The light is
**soldered**.

> **Every box is the same now.** Each one shows hockey, football and baseball (favorite
> teams first), and the red light flashes whenever the score goes up in a game with a favorite team. So
> this guide builds all four boards; "goal light" below just means that one red light.

Work through the parts in order. Each one ends with a **✅ Done when** check. If it
doesn't pass, stop there and ask Claude (see [Stuck?](#stuck) at the bottom).

| Part | What you do | Time | Ready? |
|---|---|---|---|
| 1 | Test the screen | 15 min | ✅ |
| 2 | Set up the Pi's SD card | 20 min | ✅ |
| 3 | Power up the Pi and log in | 15 min | ✅ |
| 4 | Install Stadium Pulse on the Pi | 30 min | ✅ |
| 5 | Solder and test the goal light | 45 min | ✅ |
| 6 | Connect the screen to the Pi | | ⏳ software not written yet |
| 7 | Real games, real score light | | ⏳ software not written yet |

Parts 6 and 7 need code that doesn't exist yet: a program for the screen's Qualia
board, and the piece that lets Stadium Pulse drive the light. Claude will write those
while you work on Parts 1–5.

---

## How everything connects

**The Pi never plugs into your Mac.** It gets its power from a **USB power adapter**
through its micro-USB **PWR** port, and it joins your WiFi by itself. Your Mac talks to
it **over WiFi**. The Pi then powers everything else on the board.

```
   USB power adapter ──micro-USB──► Pi Zero W (PWR port)
                                     ├ pins 2, 6, 19 ──► red goal light
                                     └ USB port ───────► Qualia ──► screen   (Part 6)

   Your Mac ── WiFi ──► Pi   (Terminal to type commands; browser to see the scoreboard)
```

- **The Pi has no screen or keyboard of its own.** You control it by typing commands in
  **Terminal** on your Mac. Those commands travel over WiFi to the Pi and run there. This
  is called **SSH**.
- **The microSD card is the Pi's hard drive.** You set it up once in your Mac (Part 2),
  then move it into the Pi, and it stays there.
- **Only two things ever plug into your Mac with a cable:**
  - the **Qualia board**, by USB-C, to load programs onto it (Part 1, and later Part 6)
  - the **microSD card**, to set it up (Part 2)
- **The Mac and the Pi must be on the same WiFi network.** The Pi Zero W only uses
  **2.4 GHz WiFi**. Most home routers offer it, often under the same name as the 5 GHz
  network.

---

## Before you start

### Parts for this board

From your order:

- 1 × square 720×720 screen (Adafruit #5795)
- 1 × Qualia ESP32-S3 board (Adafruit #5800)
- 1 × Raspberry Pi Zero W (V1.1, the original single-core Zero with WiFi)
- 1 × microSD card
- 1 × micro-USB to USB-C cable (Pi to Qualia)
- 1 × 5 mm addressable LED (PL9823), the goal light. Keep a spare nearby in case one
  gets too much heat.
- 1 × 330 Ω resistor (orange-orange-brown stripes)
- **Female-female** jumper wires (you'll cut some in half)
- Heat-shrink tubing

To power it:

- **A USB power adapter with a micro-USB cable, rated 5 V and at least 2.5 A.** The
  official Raspberry Pi micro-USB power supply is the safe choice. A good phone charger
  rated 2.5 A or more also works.
  - A laptop's USB port is **too weak**: the Pi may keep restarting.
  - A power bank works, but it runs flat.

> The 5 V 4 A barrel supplies and screw-terminal adapters aren't needed for this board.
> Keep them: the football board's LED strip may need more power than micro-USB gives.

### Tools

- Soldering iron, stand and solder
- Wire strippers and flush cutters
- A way to shrink the tubing: a heat gun, or carefully the side (not the tip) of the
  iron. A hair dryer usually isn't hot enough.
- Helping hands or tape, to hold things while you solder
- A multimeter, if you have one (optional, for checking your work)

### Other things you need

- Your Mac.
- A **USB-C cable that carries data**, Mac to Qualia. The cable that came with a Mac
  charger works.
- **A USB SD card reader**, if your Mac has no SD card slot.
- Your WiFi name and password (2.4 GHz, see above).

### Golden rules

1. **Unplug the micro-USB power before you touch any wire** on the Pi, and before
   soldering anything. Plug it back in only after you've double-checked.
2. **5 V only ever goes between the Pi's pin 2 and the LED's +5V leg.** The Pi's other
   pins run at 3.3 V, and 5 V on them can kill the Pi instantly.
3. **Never solder onto the Pi or the Qualia.** Wires reach the Pi through jumper plugs
   that push onto its pins.
4. **Power goes in only through the PWR port.** Never connect another power supply to
   the Pi's pins.
5. **Shut the Pi down before unplugging it** (`sudo poweroff`, explained in Part 3).
   Pulling the power while it's running can damage the SD card.
6. **Be gentle with the screen's ribbon cable.** Don't fold or crease it.

### Colour code for wires

Use the same colours everywhere. It makes mistakes much easier to spot.

| Colour | Means |
|---|---|
| **Red** | +5 V |
| **Black** | GND (ground) |
| **Any other colour** (e.g. yellow) | LED data |

### Soldering basics (read this if it's your first time)

- **Iron temperature:** about **330 °C (625 °F)** for leaded solder (63/37 or 60/40,
  printed on the spool). Use about **360 °C (680 °F)** for lead-free solder. If the
  solder is slow to melt, go up 10–20 °C. Don't go above about 380 °C (715 °F): the
  tip wears out faster and the LED gets too hot.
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

![Cut a jumper in half, strip 5 mm from the cut end, twist and tin](images/pi-wire.svg)

All three of the light's wires plug onto the Pi's pins. To make one, **cut a
female-female jumper wire in half**. Each half is a wire with a **plug** on one end
that pushes onto a Pi pin, and a cut end you strip about 5 mm, twist and tin. These are
called **Pi wires** below. Jumper wire colours vary; if you can't match the colour code,
wrap a bit of coloured tape near each plug.

---

## Part 1 – Test the screen

This checks that the screen and the Qualia board work, before anything else is
involved. **The Qualia plugs into your Mac** for this part, and the Mac powers it.
No soldering.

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

This happens entirely on your Mac. The Pi isn't involved yet.

1. On your Mac, install **Raspberry Pi Imager** from
   [raspberrypi.com/software](https://www.raspberrypi.com/software/).
2. Put the microSD card in your Mac (through the adapter or reader).
3. Open Raspberry Pi Imager and choose:
   - **Device:** **Raspberry Pi Zero** (your board is a Zero W V1.1, *not* a Zero 2 W)
   - **Operating system:** Raspberry Pi OS (other) → **Raspberry Pi OS Lite (32-bit)**.
     "Lite" means no desktop. It must be **32-bit**: the Zero W can't run 64-bit, and a
     64-bit card makes it blink **7 times, pause, repeat**.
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

   **These settings are how the Pi joins your WiFi and lets your Mac in.** If the WiFi
   name or password is wrong, the Pi can't be reached. The fix is to redo this part.
5. Write the card and wait for Imager to finish and verify. Then eject the card.

**✅ Done when:** Imager says the write finished successfully.

---

## Part 3 – Power up the Pi and log in

### 3a. Power up

The Pi Zero W has two micro-USB ports on its long edge, next to the mini-HDMI port:

```
   ┌──────────────────────────────────────────────┐
   │ SD                                           │
   │ card                                         │
   └──[mini-HDMI]──────────────[USB]──────[PWR]───┘
                                 ▲          ▲
                    Qualia goes here    power goes here
                         (Part 6)      (corner port)
```

1. Put the microSD card into the Pi (the slot on the short end, label side up).
2. Plug the power cable's micro-USB end into the **PWR** port: the one **at the
   corner**, furthest from the SD card.
3. Plug the power adapter into the wall.

**What you should see:** a small **green light** on the Pi flickers while it works.
**The first start takes 5–10 minutes** on the Zero W, because it sets itself up and
joins your WiFi, restarting itself once or twice along the way. Later starts take 1–2
minutes. The green light isn't a reliable "done" sign; use `ping` (below).

### 3b. Log in from your Mac (over WiFi)

**Nothing gets plugged into the Mac for this.** Your Mac finds the Pi on your WiFi by
its name, `pulse-hockey.local`.

1. **Open Terminal on your Mac:** press ⌘-Space, type `Terminal`, press Enter. A window
   with a text prompt opens. That prompt is your **Mac**. It looks something like:

   ```
   owenmanley@Owens-MacBook ~ %
   ```

2. **Check the Pi is on the WiFi.** Type this and press Enter:

   ```bash
   ping pulse-hockey.local
   ```

   - Lines like `64 bytes from 192.168.1.42 ...` mean your Mac can see the Pi. 🎉 Press
     **Ctrl-C** to stop.
   - `cannot resolve pulse-hockey.local` means it can't see the Pi yet. Wait 2 more
     minutes and try again. After 10 minutes, see [Stuck?](#stuck).
   - If your Mac asks whether Terminal may "find devices on your local network," click
     **Allow**.

3. **Log in to the Pi:**

   ```bash
   ssh owen@pulse-hockey.local
   ```

4. The first time, it asks *"Are you sure you want to continue connecting?"* Type `yes`
   and press Enter. It only asks once.
5. Enter the Pi's password (from Part 2). **Nothing appears while you type, not even
   dots.** That's normal. Type it and press Enter.
6. The prompt changes to:

   ```
   owen@pulse-hockey:~ $
   ```

   **You're now typing on the Pi.** Everything you type in this window runs on the Pi,
   not your Mac.

**How to tell where you are:** look at the prompt.

| Prompt | Commands run on |
|---|---|
| `owenmanley@...Mac... %` | your Mac |
| `owen@pulse-hockey:~ $` | the Pi |

Some steps (like Part 4's copy step) must run **on the Mac**. For those, open a second
Terminal window or tab with ⌘-T. A new tab always starts on the Mac.

**Leaving and coming back:**

- **To log out** of the Pi (it keeps running), type `exit`. The prompt goes back to
  your Mac's.
- **To shut the Pi down** before unplugging it, type `sudo poweroff`. Wait about 20
  seconds, until the green light stays off, then unplug.
- **Next time:** plug the power in, wait about a minute, then run
  `ssh owen@pulse-hockey.local` again (steps 3–6 above).

**✅ Done when:** you see `owen@pulse-hockey:~ $`.

---

## Part 4 – Install Stadium Pulse on the Pi

1. **Copy the code from your Mac to the Pi.** This runs **on the Mac**, so open a new
   Terminal tab (⌘-T). Check the prompt is your Mac's, then run:

   ```bash
   cd ~/stadium-pulse
   git archive HEAD | ssh owen@pulse-hockey.local "mkdir -p stadium-pulse && tar -x -C stadium-pulse"
   ```

   It asks for the Pi's password, then copies the code over WiFi in a few seconds. Run
   the same two lines again whenever the code changes later.

2. **Run the installer.** This runs **on the Pi**: switch to the tab whose prompt is
   `owen@pulse-hockey:~ $` and run:

   ```bash
   sudo ~/stadium-pulse/scripts/install_pi.sh
   ```

   If it asks for a password, it's the Pi's password again.

   This takes a while on a Pi Zero W (**30–60 minutes**), because it downloads and sets
   up everything. Leave it alone until it finishes.
   - Near the end it prints an **admin token**. Copy it somewhere safe; it's needed
     later to change settings from the web page.
   - This installer has never been run on a real Pi. If it stops with an error, copy
     everything it printed and send it to Claude.

3. **Open the scoreboard in your Mac's browser:**
   [http://pulse-hockey.local:8080](http://pulse-hockey.local:8080)

   It's the same simulator page you've seen on your Mac, but now running on the Pi and
   reaching you over WiFi. It uses practice (mock) games for now. From now on Stadium
   Pulse **starts by itself** whenever the Pi powers up.

4. **Optional: switch to real games.** On the Pi, run:

   ```bash
   sudo nano /opt/stadium-pulse/config/device.yaml
   ```

   Under `sports:`, change `provider: mock` to `provider: live` for each sport (NHL, NFL
   and MLB). Change the `favorite_teams:` lines to your teams if you like. To save in nano: press Ctrl-O, then
   Enter, then Ctrl-X. Then restart the app:

   ```bash
   sudo systemctl restart stadium-pulse
   ```

**✅ Done when:** the scoreboard page loads from `pulse-hockey.local:8080`.

---

## Part 5 – Solder and test the goal light

The light gets everything from the Pi: power from **pin 2** (5V) and **pin 6** (GND),
and its signal from **pin 19**. One LED uses very little power, so the micro-USB
supply easily covers it.

### 5a. Turn on the Pi's LED output (one time only)

Log in to the Pi (Part 3b) and run these one at a time:

```bash
sudo raspi-config nonint do_spi 0
echo "core_freq=250" | sudo tee -a /boot/firmware/config.txt
sudo apt install -y python3-spidev
sudo poweroff
```

- The first line turns on the Pi's SPI output, which sends the data to the LED.
- The second fixes the Pi's internal clock speed so the LED timing stays steady.
- The third installs the small library the test uses.
- The last one shuts the Pi down safely. Wait about 20 seconds, then **unplug the
  micro-USB power**. It stays unplugged until 5e.

### 5b. Find the LED's legs, *before* cutting anything

The LED has **4 legs**, and one side of its rim is **flat**. The legs' different
lengths are a clue to which is which, so **identify them before you trim them**.

The usual PL9823 order, starting from the flat side, is:

| Leg | Name | Goes to |
|---|---|---|
| 1 (flat side) | **Data In** | the resistor, then Pi **pin 19** (yellow) |
| 2 | **+5V** | Pi **pin 2** (red) |
| 3 (usually the longest) | **GND** | Pi **pin 6** (black) |
| 4 | **Data Out** | nothing: clip it short and cover it |

> ⚠️ **Check this against the picture on your LED's Amazon listing or bag.** Makers
> don't all agree, and some sellers' diagrams are known to be wrong. If yours differs,
> follow yours. If you can't tell, ask Claude and send a photo of the listing's diagram.

Once you know which leg is which, **mark it**: a dot of marker on the base next to the
Data In leg is enough. Then gently **fan the four legs apart** a little, so they can't
touch each other once wires are soldered on.

### 5c. Make three Pi wires

Make three **Pi wires** (see [Making a "Pi wire"](#making-a-pi-wire)):

1. **Yellow** (or any colour but red or black): data, to pin 19
2. **Red:** +5V, to pin 2
3. **Black:** GND, to pin 6

A jumper half is about 10 cm (4 in) long, which is fine for now. If the light needs to
sit further from the Pi in your frame, ask Claude about extending the wires. Keep the
data wire as short as practical: its signal is the weakest.

### 5d. Solder it

![The goal light's wiring: yellow Pi wire through the 330 Ω resistor to Data In and pin 19, red Pi wire from +5V to pin 2, black Pi wire from GND to pin 6, Data Out clipped and covered](images/hockey-5d-goal-light.svg)

For **every** joint: slide a short piece of heat shrink onto the wire first, then tin,
solder, let it cool, and slide the heat shrink over the joint and shrink it. **Heat
shrink on every leg** is what stops neighbouring legs from touching.

1. **Trim the LED's legs** to about 1 cm (keep your Data In mark in view).
2. **Resistor onto Data In:** trim one leg of the resistor to about 1 cm. Lay it
   alongside the LED's **Data In** leg so they overlap, and solder them together.
3. **Yellow wire onto the resistor:** trim the resistor's other leg to about 1 cm and
   solder the **yellow** Pi wire's cut end to it. Cover the resistor and both joints
   with one longer piece of heat shrink.
4. **Red wire → +5V leg.**
5. **Black wire → GND leg.**
6. **Data Out leg:** not used. Clip it very short and cover it with heat shrink.
7. If you have a larger piece of heat shrink, slide it over all the legs to hold
   everything together and stop the wires flexing at the joints.

### 5e. Check, connect, power up

**Check before power:**

- Look closely at the LED: no bare metal from one leg touching another, and no solder
  blobs bridging legs.
- Give every wire a gentle tug. Nothing should move at the joints.
- If you have a multimeter, set it to the continuity (beep) setting and touch the
  LED's **+5V** and **GND** legs. It should **not** beep. A beep means a short circuit:
  find and fix it before going on.

**Connect** (micro-USB power still unplugged), using the bottom of the picture:

1. **Red** plug → **pin 2** (outer row, 1st pin from the SD-card end).
2. **Black** plug → **pin 6** (outer row, 3rd pin).
3. **Yellow** plug → **pin 19** (inner row, 10th pin).
4. Check all three again. Then plug the micro-USB power back in and wait about a
   minute for the Pi to start.

### 5f. Run the test

Log in again from your Mac (`ssh owen@pulse-hockey.local`), then run:

```bash
python3 ~/stadium-pulse/scripts/led_test.py
```

It prints what you should see at each step:

1. The LED turns **red**, then **green**, then **blue**.
2. Then **white**.
3. Then a 5-second **red goal strobe**.

| What you see | What it means |
|---|---|
| Everything matches | 🎉 Done. |
| Red and green are swapped | Run it again with `--order GRB` and tell Claude which order was right. |
| Nothing lights at all | Unplug the power. Check the leg names match your LED's diagram, the three plugs, and the resistor joints. If all looks right, the LED may have been overheated: try the spare. |
| Random flicker or wrong colours | First reflow (re-melt) any dull-looking joints. If it continues, tell Claude: there's a known fix (a diode trick) that needs no new parts. |

Press Ctrl-C to stop the test early; it switches the LED off.

**✅ Done when:** the test runs exactly as described. Tell Claude how it went, including
whether the `--order GRB` fix was needed.

---

## Part 6 – Connect the screen to the Pi ⏳

*Not ready yet.* Claude will write:

- **A program for the Qualia** that receives each scoreboard picture from the Pi over
  USB and shows it. You'll load it the same way as the colour test in Part 1: plug the
  Qualia into your Mac, double-tap Reset, then drag a file onto TFT_S3BOOT.
- **A Stadium Pulse setting** (`display.backend`) that sends pictures to the Qualia
  instead of the browser.

The hardware step will be: unplug the Qualia from the Mac, and plug it into the **Pi**
instead with the **micro-USB to USB-C cable**. The cable goes into the Pi's **USB** port
(the middle one, *not* the corner **PWR** one, which already has the power in it). The
Qualia then gets its power and its pictures from the Pi. No soldering.

## Part 7 – Real games, real score light ⏳

*Not ready yet.* Claude will add the LED output to Stadium Pulse (`lighting.backend: spi`),
using what Part 5 taught us about your LED. After that, the board runs by itself after
every power-up: real scores on the screen, and the light goes FLASH FLASH FLASH, then
stays on for about 3 seconds whenever the score goes up in a favorite team's game.

Every box is the same, so the other three boards are built exactly like this one.
Later stages, not covered here: putting it in the frame and a diffuser over the LED.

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
| `ping` / `ssh` says it can't find `pulse-hockey.local` | Wait a few minutes after power-up. Check that the Mac is on the same WiFi network, and that the network is 2.4 GHz. If it still fails after 10 minutes, the WiFi name or password in Part 2 is probably wrong: redo Part 2. |
| `Permission denied` when logging in | Check the password. The username is the one set in Part 2 (`owen`). |
| `WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED` | Normal after redoing Part 2. On the Mac, run `ssh-keygen -R pulse-hockey.local`, then log in again. |
| A command says `command not found` or `No such file` | Check the prompt: you may be typing on the Mac when it should be the Pi, or the other way round. |
| 7 blinks, a pause, repeating | The card has the 64-bit system. Redo Part 2 with **Raspberry Pi Zero** and **Lite (32-bit)**. |
| No green light at all | Check the cable is in the **PWR** (corner) port, not the USB one. |
| The Pi keeps restarting, or the green light goes dark | The power adapter is probably too weak. Use one rated 2.5 A or more, not a laptop's USB port. |
| A solder joint is dull, lumpy or cracked | Reheat it with the iron until it flows and turns shiny. Add a tiny bit of fresh solder if needed. |
| Something gets hot | **Unplug the power immediately**, then look for a short: legs touching. |
