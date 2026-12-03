# Building the hockey board, step by step

This guide takes you from a pile of parts to a working hockey scoreboard: the 720×720
screen showing the score, and two red goal lights that go off when a team scores.

Work through the parts in order. Each one ends with a **✅ Done when** check. If it
doesn't pass, stop there and ask Claude (see [Stuck?](#stuck) at the bottom).

| Part | What you do | Time | Ready? |
|---|---|---|---|
| 1 | Test the screen | 15 min | ✅ |
| 2 | Set up the Pi's SD card | 20 min | ✅ |
| 3 | Power up the Pi and log in | 20 min | ✅ |
| 4 | Install Stadium Pulse on the Pi | 30 min | ✅ |
| 5 | Wire and test the two goal lights | 30 min | ✅ |
| 6 | Connect the screen to the Pi | | ⏳ software not written yet |
| 7 | Real games, real goal lights | | ⏳ software not written yet |

Parts 6 and 7 need code that doesn't exist yet: a program for the screen's Qualia
board, and the piece that lets Stadium Pulse drive the lights. Claude will write those
while you work on Parts 1–5.

---

## Before you start

### What you need for this board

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
- Jumper wires: **male-female** and **male-male**

Also needed:

- Your Mac, on the same WiFi network the board will use.
- A **USB-C cable that carries data**, Mac to Qualia. The cable that came with a Mac
  charger works.
- **A USB SD card reader**, if your Mac has no SD card slot. A microSD card usually
  comes with a full-size SD adapter, but not with a reader.
- **Recommended: a small solderless breadboard** (about $5, Amazon or Micro Center).
  It makes Parts 3 and 5 plug-together with no soldering, and this guide assumes you
  have one.
- Your WiFi name and password. The Pi Zero 2 W only uses **2.4 GHz WiFi**. Most home
  routers offer it, often under the same name as the 5 GHz network.

### Four golden rules

1. **Unplug the power supply before you move any wire.** Plug it back in only after
   you've double-checked.
2. **5 V only ever goes to three places:** the breadboard's **+** rail, the Pi's
   **pin 2**, and each LED's **+5V** leg. The Pi's other pins run at 3.3 V, and 5 V
   on them can kill the Pi instantly.
3. **Power the Pi one way at a time:** either through its pins from the power supply,
   or through its micro-USB **PWR** port. Never both.
4. **Be gentle with the screen's ribbon cable.** Don't fold or crease it.

---

## Part 1 – Test the screen

This checks that the screen and the Qualia board work, before anything else is
involved. Your Mac powers the Qualia, so you don't need the power supply yet.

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

> The screen runs at a safe, slightly dim backlight setting. It can be made brighter
> later with a solder jumper if needed; don't worry about it now.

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

## Part 3 – Power up the Pi and log in

### 3a. Wire the power

Here the power supply feeds the breadboard's two long side rails, and the rails feed
the Pi. Leave the supply **unplugged from the wall** until step 6.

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

Steps:

1. Put the microSD card into the Pi (the slot on the short end, label side up).
2. Plug the power supply's barrel plug into the **screw-terminal adapter**. The adapter
   is marked **+** and **–**.
3. Run a **male-male** jumper from the adapter's **+** screw to the breadboard's
   **red (+)** rail. Push the jumper's pin under the screw and tighten.
4. Run another male-male jumper from the adapter's **–** screw to the breadboard's
   **blue (–)** rail.
   - Long breadboards sometimes split each rail in the middle. Keep everything on the
     same half.
5. Using **male-female** jumpers (female end on the Pi):
   - **Pi pin 2 → red (+) rail**
   - **Pi pin 6 → blue (–) rail**
6. Check the two Pi wires once more against the diagram. Then plug the supply into the
   wall.

> **Optional shortcut:** if you have a micro-USB phone charger, you can power the Pi
> through its **PWR** port for Parts 3–4 instead (the micro-USB port at the very corner
> of the board). Then leave out step 5, so the Pi isn't powered two ways at once.

The Pi's small green light flickers while it starts. **The first start takes a few
minutes**, because it sets itself up and joins your WiFi.

### 3b. Log in from your Mac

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

## Part 5 – Wire and test the two goal lights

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
  power supply from the wall**.

### 5b. Find each LED's legs

Each 5 mm LED has **4 legs**, and one side of its rim is **flat**. The usual PL9823
order, starting from the flat side, is:

| Leg | Name | Goes to |
|---|---|---|
| 1 (flat side) | **Data In** | The resistor (LED 1), or LED 1's Data Out (LED 2) |
| 2 | **+5V** | Red (+) rail |
| 3 (usually the longest) | **GND** | Blue (–) rail |
| 4 | **Data Out** | The next LED's Data In |

> ⚠️ **Check this against the picture on your LED's Amazon listing or bag.** Makers
> don't all agree, and some sellers' diagrams are known to be wrong. If yours differs,
> follow yours and connect by **name** (Data In, +5V, GND, Data Out), not by position.
> If you can't tell, ask Claude and send a photo of the listing's diagram.

### 5c. Wire it on the breadboard

On a breadboard, every numbered **row** (5 holes across) is connected inside. Each leg
of an LED goes in its own row, so no two legs share a row.

```
 Pi pin 19 ──► row 5 ─[330 Ω resistor]─ row 10

 LED 1:  row 10 = Data In   row 11 = +5V   row 12 = GND   row 13 = Data Out
 LED 2:  row 20 = Data In   row 21 = +5V   row 22 = GND   row 23 = Data Out (not used)

 row 13 ──jumper──► row 20        (LED 1 Data Out → LED 2 Data In)
 row 11, row 21 ──jumpers──► red (+) rail
 row 12, row 22 ──jumpers──► blue (–) rail
```

Step by step, with the power supply **unplugged**:

1. Press **LED 1** into rows 10–13, with Data In in row 10.
2. Press **LED 2** into rows 20–23, with Data In in row 20.
3. Put the **resistor** across rows 5 and 10, one leg in each. It works either way
   round.
4. **Male-male jumpers:**
   - row 11 → red (+) rail
   - row 12 → blue (–) rail
   - row 21 → red (+) rail
   - row 22 → blue (–) rail
   - row 13 → row 20
5. **Male-female jumper:** **Pi pin 19 → row 5** (female end on the Pi).
6. The Pi's pin 2 and pin 6 wires from Part 3 stay where they are.
7. Check every wire against the diagram. Then plug the supply into the wall and wait
   for the Pi to start (about a minute).

### 5d. Run the test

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
| Only LED 1 works | Check the row 13 → row 20 jumper and LED 2's legs. |
| Nothing lights at all | Unplug the power, then check the LED is the right way round (leg names) and the pin 19 jumper. |
| Random flicker or wrong colours | Tell Claude. There's a known fix (a diode trick), so no new parts are needed. |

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
then gets its power from the Pi.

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
4. A **photo** of the wiring, if it's a wiring problem.

| Problem | Try this |
|---|---|
| No TFT_S3BOOT drive (Part 1) | Use a different USB-C cable (many are charge-only), and practise the double-tap timing. |
| `ssh: Could not resolve hostname` | Wait a couple of minutes after power-up. Check the WiFi is 2.4 GHz and the name and password in Part 2 were right. You can re-flash the card. |
| `Permission denied` when logging in | Check the password. The username is the one set in Part 2. |
| The Pi keeps restarting, or the green light goes dark | The power wiring may be loose. Unplug, then check pins 2 and 6 and both rails. |
| Something gets hot | **Unplug the power immediately**, then check the wiring for 5 V going somewhere it shouldn't. |
