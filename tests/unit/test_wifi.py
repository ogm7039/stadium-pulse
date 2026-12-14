from __future__ import annotations

import pytest

from stadium_pulse.config import WifiConfig
from stadium_pulse.core.clock import ManualClock
from stadium_pulse.display.board import Board
from stadium_pulse.display.render import render_board
from stadium_pulse.network.base import LinkStatus, Network, WifiError, tidy_networks
from stadium_pulse.network.nmcli import (
    HOTSPOT_CONNECTION,
    JOINED_PREFIX,
    NetworkManagerWifi,
    friendly_error,
    split_terse,
)
from stadium_pulse.network.notice import wifi_notice
from stadium_pulse.network.service import (
    CONNECTED_NOTICE_SECONDS,
    JOIN_DELAY_SECONDS,
    SetupNotActiveError,
    WifiMode,
    WifiService,
)
from stadium_pulse.network.simulated import PASSWORD, SimulatedWifi
from tests.helpers import T0

CONFIG = WifiConfig(backend="simulator", offline_grace_seconds=120, retry_minutes=5)


@pytest.fixture
def clock() -> ManualClock:
    return ManualClock(T0)


def service(clock: ManualClock, backend: SimulatedWifi | None = None) -> WifiService:
    return WifiService(backend or SimulatedWifi(), CONFIG, clock)


async def run_for(wifi: WifiService, clock: ManualClock, seconds: float, step: float = 2) -> None:
    """Tick like the runtime does, every ``step`` seconds."""
    elapsed = 0.0
    while elapsed < seconds:
        await wifi.tick()
        clock.advance(step)
        elapsed += step
    await wifi.tick()


async def in_setup(clock: ManualClock) -> tuple[WifiService, SimulatedWifi]:
    backend = SimulatedWifi()
    wifi = service(clock, backend)
    await wifi.tick()
    backend.router_on = False  # the box is now at someone else's house
    await run_for(wifi, clock, 160)
    assert wifi.mode is WifiMode.SETUP
    return wifi, backend


# -- the service ----------------------------------------------------------------------

async def test_online_at_home(clock: ManualClock) -> None:
    wifi = service(clock)
    await wifi.tick()
    assert (wifi.mode, wifi.ssid) == (WifiMode.ONLINE, "Home WiFi")
    assert wifi_notice(wifi) is None  # the scoreboard as usual


async def test_setup_network_starts_after_the_grace_period(clock: ManualClock) -> None:
    backend = SimulatedWifi()
    wifi = service(clock, backend)
    await wifi.tick()
    backend.router_on = False
    await run_for(wifi, clock, 100)
    assert wifi.mode is WifiMode.OFFLINE and backend.hotspot is None
    assert wifi_notice(wifi) is None  # it was online before: keep the (stale) scores up
    await run_for(wifi, clock, 60)
    assert wifi.mode is WifiMode.SETUP
    assert backend.hotspot == "Stadium Pulse Setup"
    # Scanned before the setup network went up; the home network is gone.
    assert [n.ssid for n in wifi.networks] == ["Neighbors", "Coffee Shop Guest"]
    notice = wifi_notice(wifi)
    assert notice is not None and notice.title == "WIFI SETUP"
    assert notice.highlight == "Stadium Pulse Setup"


async def test_box_that_never_connected_says_so(clock: ManualClock) -> None:
    backend = SimulatedWifi(known=None)  # first power-up at the recipient's house
    wifi = service(clock, backend)
    await wifi.tick()
    notice = wifi_notice(wifi)
    assert wifi.mode is WifiMode.OFFLINE
    assert notice is not None and notice.title == "CONNECTING TO WIFI"


async def test_wrong_password_brings_setup_back_with_the_reason(clock: ManualClock) -> None:
    wifi, backend = await in_setup(clock)
    wifi.request_join("Neighbors", "not-the-password")
    await wifi.tick()
    assert wifi.mode is WifiMode.SETUP and wifi.joining_ssid == "Neighbors"  # page gets its answer first
    clock.advance(JOIN_DELAY_SECONDS)
    await wifi.tick()
    assert wifi.mode is WifiMode.SETUP and backend.hotspot
    assert wifi.error == "Couldn't join Neighbors: wrong password?"
    assert wifi_notice(wifi).warning == wifi.error  # type: ignore[union-attr]


async def test_right_password_connects_and_says_so(clock: ManualClock) -> None:
    wifi, backend = await in_setup(clock)
    wifi.request_join("Neighbors", PASSWORD)
    clock.advance(JOIN_DELAY_SECONDS)
    await wifi.tick()
    assert (wifi.mode, wifi.ssid, backend.hotspot) == (WifiMode.ONLINE, "Neighbors", None)
    assert wifi_notice(wifi).title == "WIFI CONNECTED"  # type: ignore[union-attr]
    clock.advance(CONNECTED_NOTICE_SECONDS)
    assert wifi_notice(wifi) is None
    assert "Neighbors" in backend.known  # remembered for next time


async def test_joining_only_during_setup(clock: ManualClock) -> None:
    wifi = service(clock)
    await wifi.tick()
    with pytest.raises(SetupNotActiveError):
        wifi.request_join("Neighbors", PASSWORD)


async def test_saved_network_back_after_a_power_cut(clock: ManualClock) -> None:
    # The router took longer to restart than the box: setup must not trap it.
    wifi, backend = await in_setup(clock)
    backend.router_on = True
    await run_for(wifi, clock, 4 * 60)
    assert wifi.mode is WifiMode.SETUP  # retries only every retry_minutes
    await run_for(wifi, clock, 70)
    assert (wifi.mode, wifi.ssid, backend.hotspot) == (WifiMode.ONLINE, "Home WiFi", None)


async def test_no_retry_while_someone_uses_the_setup_page(clock: ManualClock) -> None:
    wifi, backend = await in_setup(clock)
    for _ in range(10):  # a minute apart, ten minutes in all
        clock.advance(60)
        wifi.page_seen()
        await wifi.tick()
    assert wifi.mode is WifiMode.SETUP and backend.hotspot


async def test_failed_retry_rescans_and_restarts_setup(clock: ManualClock) -> None:
    wifi, backend = await in_setup(clock)
    await run_for(wifi, clock, 5 * 60 + 10)
    assert wifi.mode is WifiMode.SETUP and backend.hotspot


async def test_start_setup_on_request(clock: ManualClock) -> None:
    backend = SimulatedWifi()
    wifi = service(clock, backend)
    await wifi.tick()
    wifi.request_setup()
    await wifi.tick()
    assert wifi.mode is WifiMode.SETUP and backend.hotspot
    assert "Home WiFi" in [n.ssid for n in wifi.networks]


async def test_restart_during_setup_picks_it_up(clock: ManualClock) -> None:
    backend = SimulatedWifi()
    backend.hotspot = "Stadium Pulse Setup"
    wifi = service(clock, backend)
    await wifi.tick()
    assert wifi.mode is WifiMode.SETUP


class BrokenHotspot(SimulatedWifi):
    async def start_hotspot(self, ssid: str, password: str | None) -> None:
        raise WifiError("no AP mode")


async def test_setup_network_failing_to_start_is_retried(clock: ManualClock) -> None:
    backend = BrokenHotspot(known=None)
    wifi = service(clock, backend)
    await run_for(wifi, clock, 130)
    assert wifi.mode is WifiMode.OFFLINE  # logged, and tried again after another grace period


def test_notice_draws(clock: ManualClock) -> None:
    from stadium_pulse.display.board import Notice

    notice = Notice("WIFI SETUP", ("On your phone, join", "this WiFi network:"),
                    "Stadium Pulse Setup", ("A page opens",), "Couldn't join X: wrong password?")
    image = render_board(Board(notice=notice)).convert("RGB")
    yellow = [p for p in image.getdata() if p[0] > 200 and p[1] > 160 and p[2] < 80]
    assert len(yellow) > 3000  # the network name's pill


# -- nmcli --------------------------------------------------------------------------

def test_split_terse_unescapes() -> None:
    assert split_terse(r"wlan0:wifi:connected:Bob\:s \\ WiFi") == \
        ["wlan0", "wifi", "connected", "Bob:s \\ WiFi"]
    assert split_terse(":55:") == ["", "55", ""]


def test_friendly_errors() -> None:
    assert friendly_error("Error: Connection activation failed: Secrets were required, but not "
                          "provided.") == "wrong password?"
    assert "not found" in friendly_error("Error: No network with SSID 'x' found.")
    assert friendly_error("") == "unknown error"


class FakeNmcli:
    def __init__(self, replies: dict[str, tuple[int, str, str]] | None = None) -> None:
        self.calls: list[list[str]] = []
        self.replies = replies or {}

    async def __call__(self, args: list[str], timeout: float) -> tuple[int, str, str]:
        self.calls.append(args)
        joined = " ".join(args)
        for key, reply in self.replies.items():
            if key in joined:
                return reply
        return 0, "", ""


async def no_sleep(_: float) -> None:
    return None


def nm(fake: FakeNmcli) -> NetworkManagerWifi:
    return NetworkManagerWifi("wlan0", run=fake, sleep=no_sleep)


async def test_nmcli_status() -> None:
    fake = FakeNmcli({
        "device status": (0, "eth0:ethernet:unavailable:\nwlan0:wifi:connected:preconfigured\n", ""),
        "802-11-wireless.ssid": (0, "IT burns: 2.4\n", ""),
    })
    assert await nm(fake).status() == LinkStatus(connected=True, ssid="IT burns: 2.4")

    hotspot = FakeNmcli({"device status": (0, f"wlan0:wifi:connected:{HOTSPOT_CONNECTION}\n", "")})
    assert (await nm(hotspot).status()).hotspot

    down = FakeNmcli({"device status": (0, "wlan0:wifi:disconnected:\n", "")})
    assert await nm(down).status() == LinkStatus(connected=False, ssid=None)

    with pytest.raises(WifiError):
        await nm(FakeNmcli({"device status": (0, "eth0:ethernet:connected:x\n", "")})).status()


async def test_nmcli_scan() -> None:
    listing = "Home:80:WPA2\nHome:40:WPA2\n:70:WPA2\nCafe:30:\nOld\\:Net:20:--\n"
    fake = FakeNmcli({"wifi list": (0, listing, "")})
    assert await nm(fake).scan() == [
        Network("Home", 80, True), Network("Cafe", 30, False), Network("Old:Net", 20, False)]


async def test_nmcli_hotspot_commands() -> None:
    fake = FakeNmcli()
    await nm(fake).start_hotspot("Stadium Pulse Setup", None)
    add = next(c for c in fake.calls if c[:2] == ["connection", "add"])
    assert "ap" in add and "shared" in add and "Stadium Pulse Setup" in add
    assert "wifi-sec.psk" not in add  # open network
    assert fake.calls[-1][-3:] == ["up", "id", HOTSPOT_CONNECTION]

    secured = FakeNmcli()
    await nm(secured).start_hotspot("Setup", "goalgoalgoal")
    add = next(c for c in secured.calls if c[:2] == ["connection", "add"])
    assert add[-2:] == ["wifi-sec.psk", "goalgoalgoal"]


async def test_nmcli_failed_join_forgets_the_network() -> None:
    fake = FakeNmcli({"connection up": (4, "", "Error: Connection activation failed: "
                                              "Secrets were required, but not provided.")})
    with pytest.raises(WifiError, match="wrong password"):
        await nm(fake).join("Neighbors", "wrongpass", 45)
    assert fake.calls[-1] == ["connection", "delete", "id", JOINED_PREFIX + "Neighbors"]


async def test_nmcli_reconnect_known() -> None:
    none_in_range = FakeNmcli({"device connect": (10, "", "Error: no suitable connection")})
    assert await nm(none_in_range).reconnect_known(40) is False
    found = FakeNmcli({"device status": (0, "wlan0:wifi:connected:home\n", ""),
                       "802-11-wireless.ssid": (0, "Home\n", "")})
    assert await nm(found).reconnect_known(40) is True


def test_tidy_networks() -> None:
    nets = [Network("A", 10, True), Network("A", 60, True), Network("", 90, True),
            Network("Setup", 99, False), Network("B", None, False)]
    assert tidy_networks(nets, exclude="Setup") == [Network("A", 60, True), Network("B", None, False)]
