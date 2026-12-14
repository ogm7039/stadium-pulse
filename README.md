# Stadium Pulse

Software for a Raspberry Pi sports scoreboard: a 720×720 square LCD showing a clean,
broadcast-style score bug for hockey (NHL), football (NFL) and baseball (MLB), plus
**one red light** that goes FLASH FLASH FLASH, then stays on for about 3 seconds,
whenever the score goes up in a game with one of your favorite teams. The screen never flashes; the light does the celebrating.

Every box is the same. The football screen shows the field (ball, direction, line to
gain); the baseball screen shows the runners on base, the count and outs.
Everything runs on an ordinary computer with **simulated games, a virtual screen and virtual lights**, with no
hardware and no internet needed.

## Quick start

```bash
python3.11 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m stadium_pulse --config config/example.yaml
# open http://localhost:8080
```

In the web UI you can:

- **Games**: Auto mode (favorites first), or click *Show* to pin a game.
- **Simulation**: *Next step* walks the scripted game forward (goals, penalties,
  intermissions, delayed data, missing fields…). *Autoplay* steps every live game
  on a timer. *Simulate outage* makes a provider fail so you can see stale-data handling.
- **Score light**: watch the virtual light, or test it.
- **Settings**: favorite teams, brightness.

Other commands:

```bash
.venv/bin/pytest                                         # full test suite (no network/hardware)
.venv/bin/python -m stadium_pulse --config X.yaml --check  # validate a config
.venv/bin/python scripts/preview_frames.py nfl --sheet     # render frames to PNGs in var/preview/
```

## How it chooses a game

With **Auto** on, it shows the first of these that exists:

1. a favorite team's live game: football first (it's only once a week), then hockey, then baseball;
2. any live game: hockey, then football, then baseball;
3. a favorite's game that ended recently (`selection.final_hold_minutes`, default 3 h), latest first;
4. the next favorite game, whichever sport's comes first (start time and day);
5. the next game of any team;
6. a "no games" screen.

These orders are fixed; `sports:` only says which sports are on. It stays on the
current game while that game is still in the same step, but an earlier step always
takes over (a favorite going live interrupts a generic game). Picking a game by hand
switches to manual. The choice is saved in `state_dir/selection.json` and survives
restarts. The light reacts only to the game on screen, and only if a favorite team plays in it.

## Configuration

`config/example.yaml` documents every option. Validation is strict: unknown keys and
bad values stop startup with a clear message.
Secrets and machine-specific values come from the environment (see `.env.example`):

| Variable | Purpose |
|----------|---------|
| `STADIUM_PULSE_CONFIG` | config file path (instead of `--config`) |
| `STADIUM_PULSE_ADMIN_TOKEN` | if set, every change via the API/UI needs this token |
| `STADIUM_PULSE_STATE_DIR` | where selection and settings are saved |
| `STADIUM_PULSE_LOG_LEVEL` | `DEBUG` / `INFO` / … |

## Architecture

```
providers (mock, live MLB/NHL/NFL)        sports/<sport>/rules.py
        │  normalized Game snapshots           │ sport-specific events
        ▼                                      ▼
core/orchestrator.GameService ──► core/state_monitor.GameTracker ──► EventBus
  selection · polling · retries      baseline · dedupe · confirmed/inferred      │
        │ GameView                                                                │
        ├──────────────► display/ (board → render → image → sink) ◄───────────────┤
        ├──────────────► lighting/ (director → LightingFrame → output) ◄──────────┘
        └──────────────► api/ (REST + WebSocket) → web/ (browser UI)
```

| Package | Responsibility |
|---------|----------------|
| `models/` | Pydantic models. **`None` always means unknown.** Never substitute 0 or "bases empty". |
| `providers/` | `GameProvider` interface, the deterministic mock provider with scripted games, and live providers (`mlb/`: MLB Stats API, `nhl/`: NHL web API, `nfl/`: ESPN). |
| `core/` | Game selection, polling, retry/backoff, freshness, event detection, event bus, persistence. No sport parsing, no hardware. |
| `sports/` | Per-sport event rules and football field math. |
| `display/` | `board.py` decides what to show, `render.py` draws it at 720×720 (Pillow, bundled Barlow font), `logos.py` caches ESPN team logos. `DisplaySink` implementations: browser simulator, HDMI (pygame). |
| `lighting/` | The score-light director (`score_light.py`) and `LightingOutput` backends (simulator; SPI placeholder). |
| `services/` | Composition root (`runtime.py`), settings, simulation, WebSocket fan-out. |
| `api/`, `web/` | FastAPI routes, security middleware, vanilla JS UI. |

### Event reliability

- The first snapshot of a game is a **baseline**, so selecting a game or restarting never
  celebrates goals that already happened.
- After a data outage longer than `stale_after_seconds`, the tracker **re-syncs**
  instead of celebrating goals it missed.
- The light fires as soon as a polled score goes up, like a stadium horn, for either
  team, in a game with a favorite team. Other games are shown quietly. A score that goes back down (a goal called back) just updates quietly.
  Implausible jumps (e.g. +5 goals) only update the score.
- Fields that go missing are ignored, not treated as a change.

## API

| Method | Path | Notes |
|--------|------|-------|
| GET | `/api/health` | liveness, task state, data freshness, last errors |
| GET | `/api/status` | everything the UI shows |
| GET | `/api/display/frame` | current frame (base64 PNG, simulator only) |
| PUT | `/api/selection` | `{"mode":"auto"}` or `{"mode":"manual","sport":"nhl","game_id":"…"}` |
| GET/PUT | `/api/settings` | favorite teams, brightness |
| POST | `/api/lighting/effect`, `/api/lighting/reset`, `/api/display/message` | test the light (`{"effect":"score"}`), show a message |
| POST | `/api/sim/advance`, `/reset`, `/outage`, `/autoplay` | simulation control |
| GET | `/api/wifi` | WiFi state, setup network, scanned networks |
| POST | `/api/wifi/join` | `{"ssid":…, "password":…}`: **no token needed**, only works while the setup network is up |
| POST | `/api/wifi/setup`, `/api/wifi/simulate` | start WiFi setup now; switch the simulator's pretend router |
| WS | `/ws` | pushes state JSON, lighting frames, events and binary PNG screen frames |

Write requests must be `application/json` (blocks cross-site form posts). They also need
`X-Admin-Token` when a token is configured.

## WiFi setup (boxes given as gifts)

A box can't know the recipient's WiFi in advance. When it has been off WiFi for
`wifi.offline_grace_seconds` (2 min), it starts its own open network,
**Stadium Pulse Setup**, and the screen says to join it from a phone. The phone then
opens the setup page by itself (a captive portal, like hotel WiFi): pick the network,
type the password, Connect.

- A wrong password brings the setup network back, with the reason on the page and the screen.
- Every `wifi.retry_minutes` (5) it briefly tries the networks it already knows, so a
  router that restarts slower than the box after a power cut doesn't leave it stuck in
  setup. It doesn't do that while someone has the setup page open.
- You can also add a network ahead of time over SSH:
  `sudo nmcli connection add type wifi con-name gift ssid "Their WiFi" wifi-sec.key-mgmt wpa-psk wifi-sec.psk "password"`.

Code: `stadium_pulse/network/` (`service.py` decides, `nmcli.py` talks to NetworkManager,
`simulated.py` pretends), `api/captive.py`, `web/setup.html`. In the simulator, the WiFi
card has a pretend router switch and a button to start setup; every password is `password`.
**Not yet tried on a real Pi.**

## Raspberry Pi deployment

```bash
git clone <repo> && cd stadium-pulse
sudo scripts/install_pi.sh
```

The script installs to `/opt/stadium-pulse`, creates a `stadium` service user and a venv,
and copies the example config to `config/device.yaml`. It writes
`/etc/stadium-pulse.env` with a random admin token and enables
[`deploy/stadium-pulse.service`](deploy/stadium-pulse.service), which restarts on failure
and shuts down gracefully. Logs: `journalctl -u stadium-pulse -f`. Health:
`curl localhost:8080/api/health`.

> The install script and service have **not yet been run on a real Pi**.

## Status and limitations

- ✅ Mock data, game selection, virtual screen, virtual lights, event detection, web UI, tests.
- ✅ **720×720 LCD scoreboard** (team rows with logos on top, per-sport panel below) rendered with Pillow; `display.backend: hdmi` shows it full screen via pygame. Not yet run on a Pi or the panel.
- ✅ **Live MLB** (`provider: live` for `mlb`) from the MLB Stats API, tested against saved real responses.
- ✅ **Live NHL** (`provider: live` for `nhl`) from the NHL web API, score only. Verified against recorded live games (power plays, empty net, intermissions).
- ✅ **Live NFL** (`provider: live` for `nfl`) from ESPN's site API, score only. Verified against a recorded live game (drives, kickoffs, halftime). See [docs/data-providers.md](docs/data-providers.md).
- ⏳ **Real LED** (`lighting.backend: spi`): a placeholder that fails clearly.
  See [docs/hardware.md](docs/hardware.md).
- ⏳ **Real screen**: the panel is driven by a Qualia ESP32-S3, not HDMI; that link isn't written yet.
- Football coordinates and the on-screen field: [docs/football-field.md](docs/football-field.md).
