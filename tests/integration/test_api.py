"""HTTP API end-to-end with the mock providers (no network, no hardware)."""

from __future__ import annotations

import base64
import io
import json
from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml
from PIL import Image
from fastapi.testclient import TestClient

from stadium_pulse.api.app import create_app
from stadium_pulse.config import load_config
from stadium_pulse.core.clock import ManualClock
from stadium_pulse.models import Sport
from stadium_pulse.providers.mlb import MlbStatsProvider
from stadium_pulse.providers.nfl import EspnNflProvider
from stadium_pulse.providers.nhl import NhlWebProvider
from stadium_pulse.services.runtime import Runtime, build_providers
from tests.conftest import CONFIG_DIR

JSON = {"Content-Type": "application/json"}


def make_runtime(tmp_path: Path, edition: str = "hockey", token: str | None = None) -> Runtime:
    env = {"STADIUM_PULSE_STATE_DIR": str(tmp_path / "state")}
    if token:
        env["STADIUM_PULSE_ADMIN_TOKEN"] = token
    config = load_config(CONFIG_DIR / f"{edition}.example.yaml", env=env)
    return Runtime(config, clock=ManualClock())


@pytest.fixture
def runtime(tmp_path: Path) -> Runtime:
    return make_runtime(tmp_path)


@pytest.fixture
def client(runtime: Runtime) -> Iterator[TestClient]:
    with TestClient(create_app(runtime, run_background=False)) as c:
        yield c


async def _cycle(runtime: Runtime) -> None:
    await runtime.games.cycle()


def cycle(client: TestClient, runtime: Runtime) -> None:
    client.portal.call(_cycle, runtime)  # run one game-service cycle on the app's loop


def test_index_and_static_assets(client: TestClient) -> None:
    page = client.get("/")
    assert page.status_code == 200 and "Stadium Pulse" in page.text
    assert page.headers["X-Frame-Options"] == "DENY"
    assert client.get("/app.js").status_code == 200


def test_health_and_status(client: TestClient, runtime: Runtime) -> None:
    cycle(client, runtime)
    health = client.get("/api/health").json()
    assert health["edition"] == "hockey"
    assert health["data_freshness"] == "fresh"
    status = client.get("/api/status").json()
    assert set(status["catalog"]) == {"nhl", "nfl", "mlb"}
    assert status["view"]["ref"]["sport"] == "nhl"
    assert status["lighting"]["effects"] == ["goal_away", "goal_home"]


def test_manual_selection_persists_across_restart(tmp_path: Path) -> None:
    runtime = make_runtime(tmp_path)
    with TestClient(create_app(runtime, run_background=False)) as client:
        cycle(client, runtime)
        r = client.put("/api/selection", json={"mode": "manual", "sport": "mlb",
                                               "game_id": "mlb-lad-sf"})
        assert r.status_code == 200
        cycle(client, runtime)
        assert client.get("/api/status").json()["view"]["ref"]["game_id"] == "mlb-lad-sf"

    restarted = make_runtime(tmp_path)
    with TestClient(create_app(restarted, run_background=False)) as client:
        cycle(client, restarted)
        view = client.get("/api/status").json()["view"]
        assert view["ref"]["game_id"] == "mlb-lad-sf" and view["reason"] == "manual"
        client.put("/api/selection", json={"mode": "auto"})
        cycle(client, restarted)
        assert client.get("/api/status").json()["view"]["reason"] != "manual"


@pytest.mark.parametrize("body, code", [
    ({"mode": "manual", "sport": "nhl", "game_id": "no-such-game"}, 404),
    ({"mode": "manual", "sport": "nhl"}, 422),
    ({"mode": "manual", "sport": "nba", "game_id": "x"}, 422),
    ({"mode": "manual", "sport": "nhl", "game_id": "<script>"}, 422),
    ({"mode": "sideways"}, 422),
    ({"mode": "auto", "extra": 1}, 422),
])
def test_selection_validation(client: TestClient, runtime: Runtime, body: dict, code: int) -> None:
    cycle(client, runtime)
    assert client.put("/api/selection", json=body).status_code == code


def test_simulation_drives_events_and_lights(client: TestClient, runtime: Runtime) -> None:
    cycle(client, runtime)
    for _ in range(4):  # puck drop .. BOS goal
        r = client.post("/api/sim/advance", json={"sport": "nhl", "game_id": "nhl-bos-tor"})
        assert r.status_code == 200
        cycle(client, runtime)
    status = client.get("/api/status").json()
    assert status["view"]["ref"]["game_id"] == "nhl-bos-tor"  # favorite went live
    # Newest first: the goal is published right after the score change.
    assert [e["type"] for e in status["events"]][:2] == ["goal_scored", "score_changed"]
    client.portal.call(runtime.lighting.tick)
    assert client.get("/api/status").json()["lighting"]["frame"]["lamps"]["goal_away"] is True

    frame = client.get("/api/display/frame").json()
    assert (frame["width"], frame["height"], frame["format"]) == (720, 720, "png")
    image = Image.open(io.BytesIO(base64.b64decode(frame["png_base64"])))
    assert image.size == (720, 720)


def test_outage_toggle_reports_stale(client: TestClient, runtime: Runtime) -> None:
    cycle(client, runtime)
    assert client.post("/api/sim/outage", json={"sport": "nhl", "enabled": True}).status_code == 200
    runtime.clock.advance(120)  # type: ignore[attr-defined]
    cycle(client, runtime)
    view = client.get("/api/status").json()["view"]
    assert view["health"]["freshness"] == "stale"
    assert "outage" in view["health"]["last_error"]
    assert client.get("/api/health").status_code == 200


def test_settings_update_validate_and_reset(client: TestClient, runtime: Runtime) -> None:
    r = client.put("/api/settings", json={"brightness": 40, "favorite_teams": {"nhl": ["nyr"]}})
    assert r.status_code == 200
    assert r.json()["favorite_teams"]["nhl"] == ["NYR"]
    assert client.put("/api/settings", json={"brightness": 400}).status_code == 422
    assert client.put("/api/settings", json={"favorite_teams": {"nba": ["BOS"]}}).status_code == 422
    assert client.put("/api/settings", json={"surprise": True}).status_code == 422
    assert client.post("/api/settings/reset", json={}).json()["brightness"] == 100


def test_old_settings_file_with_retired_keys_still_loads(tmp_path: Path) -> None:
    state = tmp_path / "state"
    state.mkdir()
    (state / "settings.json").write_text(json.dumps({
        "favorite_teams": {"nhl": ["NYR"]}, "brightness": 55, "football_orientation": "fixed",
        "goal_light_seconds": 9, "celebration_seconds": 6}))
    runtime = make_runtime(tmp_path)
    assert runtime.settings.current.brightness == 55  # kept, not reset to defaults
    assert runtime.settings.current.favorite_teams[Sport.NHL] == ["NYR"]


def test_effects_and_messages(client: TestClient) -> None:
    assert client.post("/api/lighting/effect", json={"effect": "goal_home"}).status_code == 200
    assert client.post("/api/lighting/effect", json={"effect": "laser"}).status_code == 422
    assert client.post("/api/lighting/reset", json={}).status_code == 200
    assert client.post("/api/display/message", json={"text": "HELLO"}).status_code == 200
    assert client.post("/api/display/message", json={"text": "x" * 100}).status_code == 422


def test_non_json_writes_rejected(client: TestClient) -> None:
    r = client.post("/api/lighting/reset", content="a=1",
                    headers={"Content-Type": "application/x-www-form-urlencoded"})
    assert r.status_code == 415


def test_admin_token_required_when_configured(tmp_path: Path) -> None:
    runtime = make_runtime(tmp_path, token="letmein")
    with TestClient(create_app(runtime, run_background=False)) as client:
        assert client.get("/api/status").json()["auth_required"] is True
        body = {"effect": "goal_home"}
        assert client.post("/api/lighting/effect", json=body).status_code == 401
        bad = client.post("/api/lighting/effect", json=body, headers={"X-Admin-Token": "nope"})
        assert bad.status_code == 401
        ok = client.post("/api/lighting/effect", json=body, headers={"X-Admin-Token": "letmein"})
        assert ok.status_code == 200
        assert client.get("/api/health").status_code == 200  # reads stay open


def test_websocket_sends_state_and_frame(client: TestClient) -> None:
    with client.websocket_connect("/ws") as ws:
        first = ws.receive_json()
        assert first["type"] == "state"
        assert ws.receive_bytes().startswith(b"\x89PNG")


def test_websocket_rejects_foreign_origin(client: TestClient) -> None:
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect), client.websocket_connect(
            "/ws", headers={"origin": "http://evil.example"}) as ws:
        ws.receive_json()


@pytest.mark.parametrize("edition", ["football", "baseball"])
def test_other_editions_boot(tmp_path: Path, edition: str) -> None:
    runtime = make_runtime(tmp_path, edition)
    with TestClient(create_app(runtime, run_background=False)) as client:
        cycle(client, runtime)
        status = client.get("/api/status").json()
        assert status["device"]["edition"] == edition
        assert status["view"]["ref"]["sport"] == status["device"]["primary_sport"]


def test_live_providers_are_the_real_ones(tmp_path: Path) -> None:
    path = tmp_path / "live.yaml"
    path.write_text(yaml.safe_dump({"device": {"edition": "hockey"},
                                    "sports": [{"sport": s, "provider": "live"}
                                               for s in ("nhl", "mlb", "nfl")]}))
    providers = build_providers(load_config(path, env={}), ManualClock())
    assert isinstance(providers[Sport.MLB], MlbStatsProvider)
    assert isinstance(providers[Sport.NHL], NhlWebProvider)
    assert isinstance(providers[Sport.NFL], EspnNflProvider)
