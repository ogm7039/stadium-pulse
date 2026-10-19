# Stadium Pulse

Software for a family of Raspberry Pi sports scoreboards: a 960×320 LCD bar showing a
clean, broadcast-style score bug, plus sport-specific lights. The screen never flashes;
the lights do the celebrating.

| Edition | Lights |
|---------|--------|
| **Hockey** (NHL) | two goal lamps, one per team |
| **Football** (NFL) | LED strip showing ball position: end zone + 100 field LEDs + end zone |
| **Baseball** (MLB) | one lamp per base + a home-run strip |

All three run the same code. A YAML file picks the edition. Everything runs on an
ordinary computer with **simulated games, a virtual screen and virtual lights**, with no
hardware and no internet needed.

## Quick start

```bash
python3.11 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m stadium_pulse --config config/hockey.example.yaml
# open http://localhost:8080
```

In the web UI you can:

- **Games**: Auto mode (favorites first), or click *Show* to pin a game.
- **Simulation**: *Next step* walks the scripted game forward (goals, penalties,
  intermissions, delayed data, missing fields…). *Autoplay* steps every live game
  on a timer. *Simulate outage* makes a provider fail so you can see stale-data handling.
- **Lights**: watch the virtual lamps and strips, or fire test effects.
- **Settings**: favorite teams, brightness, football strip direction, effect lengths.

Try `config/football.example.yaml` and `config/baseball.example.yaml` too.

Other commands:

```bash
.venv/bin/pytest                                         # full test suite (no network/hardware)
.venv/bin/python -m stadium_pulse --config X.yaml --check  # validate a config
.venv/bin/python scripts/preview_frames.py mlb --sheet     # render frames to PNGs in var/preview/
```

## How it chooses a game

With **Auto** on, it shows:

1. a live game with a favorite team (sports in config order),
2. any live game, primary sport first,
3. a favorite's game that ended recently (`selection.final_hold_minutes`),
4. the favorite's next game (start time and day),
5. the next game of any team.

It stays on the current game while that game is still in the top tier. Picking a game
by hand switches to manual. The choice is saved in `state_dir/selection.json` and
survives restarts. Listing extra sports in `sports:` lets the device fall back to them
in the off-season. The lights only react to the edition's own sport.

## Configuration

`config/*.example.yaml` documents every option. Validation is strict: unknown keys,
bad values and a missing primary sport all stop startup with a clear message.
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
| `display/` | `board.py` decides what to show, `render.py` draws it at 960×320 (Pillow, bundled Barlow font), `logos.py` caches ESPN team logos. `DisplaySink` implementations: browser simulator, HDMI (pygame). |
| `lighting/` | Per-edition directors (sport behavior) and `LightingOutput` backends (hardware). |
| `services/` | Composition root (`runtime.py`), settings, simulation, WebSocket fan-out. |
| `api/`, `web/` | FastAPI routes, security middleware, vanilla JS UI. |

### Event reliability

- The first snapshot of a game is a **baseline**, so selecting a game or restarting never
  celebrates goals that already happened.
- After a data outage longer than `stale_after_seconds`, the tracker **re-syncs**
  instead of celebrating goals it missed.
- The lights celebrate as soon as a polled score goes up, like a stadium horn. A score
  that goes back down (a goal called back) just updates quietly. For MLB, scoring plays
  also confirm runs and flag home runs, and a late confirmation never celebrates twice.
  Implausible jumps (e.g. +5 goals) only update the score.
- Fields that go missing are ignored, not treated as a change. Lights hold the last
  known value for `hold_unknown_seconds`, then go dark.

## API

| Method | Path | Notes |
|--------|------|-------|
| GET | `/api/health` | liveness, task state, data freshness, last errors |
| GET | `/api/status` | everything the UI shows |
| GET | `/api/display/frame` | current frame (base64 PNG, simulator only) |
| PUT | `/api/selection` | `{"mode":"auto"}` or `{"mode":"manual","sport":"nhl","game_id":"…"}` |
| GET/PUT | `/api/settings` | favorites, brightness, orientation, durations |
| POST | `/api/lighting/effect`, `/api/lighting/reset`, `/api/display/message` | test effects |
| POST | `/api/sim/advance`, `/reset`, `/outage`, `/autoplay` | simulation control |
| WS | `/ws` | pushes state JSON, lighting frames, events and binary PNG screen frames |

Write requests must be `application/json` (blocks cross-site form posts). They also need
`X-Admin-Token` when a token is configured.

## Raspberry Pi deployment

```bash
git clone <repo> && cd stadium-pulse
sudo scripts/install_pi.sh hockey      # or football / baseball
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
- ✅ **960×320 LCD scoreboard** (team rows with logos, per-sport panel) rendered with Pillow; `display.backend: hdmi` shows it full screen via pygame. Not yet run on a Pi or the panel.
- ✅ **Live MLB** (`provider: live` for `mlb`) from the MLB Stats API, tested against saved real responses.
- ✅ **Live NHL** (`provider: live` for `nhl`) from the NHL web API, score only. Live-game details (strength, intermission clock) are not yet checked against a real live game.
- ✅ **Live NFL** (`provider: live` for `nfl`) from ESPN's site API, score only. The live down/distance/field position block is not yet checked against a real live game. See [docs/data-providers.md](docs/data-providers.md).
- ⏳ **Lighting drivers** (GPIO, serial): explicit placeholders that fail clearly.
  See [docs/hardware.md](docs/hardware.md).
- Football coordinates and strip mapping: [docs/football-field.md](docs/football-field.md).
