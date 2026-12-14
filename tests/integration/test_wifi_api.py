"""WiFi setup over HTTP, with the simulated WiFi (no network changes)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from stadium_pulse.api.app import create_app
from stadium_pulse.network.simulated import PASSWORD
from stadium_pulse.services.runtime import Runtime
from tests.integration.test_api import make_runtime

TOKEN = "letmein"
ADMIN = {"X-Admin-Token": TOKEN}


@pytest.fixture
def runtime(tmp_path: Path) -> Runtime:
    return make_runtime(tmp_path, token=TOKEN)


@pytest.fixture
def client(runtime: Runtime) -> Iterator[TestClient]:
    with TestClient(create_app(runtime, run_background=False), base_url="http://localhost") as c:
        yield c


def tick(client: TestClient, runtime: Runtime) -> None:
    assert runtime.wifi is not None
    client.portal.call(runtime.wifi.tick)


def start_setup(client: TestClient, runtime: Runtime) -> None:
    tick(client, runtime)
    assert client.post("/api/wifi/setup", json={}, headers=ADMIN).status_code == 200
    tick(client, runtime)
    assert client.get("/api/wifi").json()["mode"] == "setup"


def test_status_and_setup_needs_the_token(client: TestClient, runtime: Runtime) -> None:
    tick(client, runtime)
    status = client.get("/api/wifi").json()
    assert (status["mode"], status["ssid"], status["backend"]) == ("online", "Home WiFi", "simulator")
    assert client.get("/api/status").json()["wifi"]["mode"] == "online"
    assert client.post("/api/wifi/setup", json={}).status_code == 401


def test_join_only_during_setup(client: TestClient, runtime: Runtime) -> None:
    tick(client, runtime)
    r = client.post("/api/wifi/join", json={"ssid": "Neighbors", "password": PASSWORD})
    assert r.status_code == 409


def test_recipient_joins_without_the_admin_token(client: TestClient, runtime: Runtime) -> None:
    start_setup(client, runtime)
    page = client.get("/setup.html")
    assert page.status_code == 200 and "Connect your scoreboard" in page.text
    assert client.post("/api/wifi/join", json={"ssid": "Neighbors", "password": "short"}).status_code == 422
    r = client.post("/api/wifi/join", json={"ssid": "Neighbors", "password": PASSWORD})
    assert r.status_code == 200
    runtime.clock.advance(5)  # type: ignore[attr-defined]
    tick(client, runtime)
    status = client.get("/api/wifi").json()
    assert (status["mode"], status["ssid"]) == ("online", "Neighbors")


def test_phones_are_sent_to_the_setup_page(client: TestClient, runtime: Runtime) -> None:
    tick(client, runtime)
    apple = {"host": "captive.apple.com"}
    assert client.get("/hotspot-detect.html", headers=apple, follow_redirects=False).status_code == 404
    start_setup(client, runtime)
    r = client.get("/hotspot-detect.html", headers=apple, follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "http://10.42.0.1/setup.html"
    android = client.get("/generate_204", headers={"host": "connectivitycheck.gstatic.com"},
                         follow_redirects=False)
    assert android.status_code == 302
    home = client.get("/", headers={"host": "10.42.0.1"}, follow_redirects=False)
    assert home.status_code == 302 and home.headers["location"] == "/setup.html"
    # The box's own names keep working (the simulator UI on the Mac).
    assert client.get("/", headers={"host": "localhost:8080"}).status_code == 200
    assert client.get("/", headers={"host": "pulse-hockey.local:8080"}).status_code == 200


def test_screen_shows_the_setup_steps(client: TestClient, runtime: Runtime) -> None:
    start_setup(client, runtime)
    notice = runtime._screen_notice()
    assert notice is not None and notice.highlight == "Stadium Pulse Setup"


def test_pretend_router(client: TestClient, runtime: Runtime) -> None:
    r = client.post("/api/wifi/simulate", json={"on": False}, headers=ADMIN)
    assert r.status_code == 200
    assert client.get("/api/wifi").json()["router_on"] is False
