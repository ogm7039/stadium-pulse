"""WiFi through NetworkManager's ``nmcli`` (Raspberry Pi OS Bookworm and newer).

Needs, from ``scripts/install_pi.sh``:

* a polkit rule letting the service user manage NetworkManager;
* ``/etc/NetworkManager/dnsmasq-shared.d/stadium-pulse.conf`` pointing every DNS
  name at the box while the setup network is up, so phones open the setup page.

Not yet run on a real Pi (written 2026-12-14 against the nmcli manual).
Passwords are passed to nmcli as arguments, so they show in ``ps`` for a moment;
nothing else runs on these boxes.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable

from stadium_pulse.network.base import PORTAL_IP, LinkStatus, Network, WifiError, tidy_networks

log = logging.getLogger(__name__)

HOTSPOT_CONNECTION = "stadium-pulse-setup"
JOINED_PREFIX = "stadium-pulse: "  # profiles made by the setup page

Runner = Callable[[list[str], float], Awaitable[tuple[int, str, str]]]


async def run_nmcli(args: list[str], timeout: float) -> tuple[int, str, str]:
    try:
        proc = await asyncio.create_subprocess_exec(
            "nmcli", *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    except FileNotFoundError as exc:
        raise WifiError("nmcli not found: is NetworkManager installed?") from exc
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        return 124, "", "timed out"
    return proc.returncode or 0, out.decode(errors="replace"), err.decode(errors="replace")


def split_terse(line: str) -> list[str]:
    """Split one line of ``nmcli -t`` output: fields joined by ':', with ':' and
    '\\' inside a value escaped by a backslash."""
    fields, current, chars = [], [], iter(line)
    for ch in chars:
        if ch == "\\":
            current.append(next(chars, ""))
        elif ch == ":":
            fields.append("".join(current))
            current = []
        else:
            current.append(ch)
    fields.append("".join(current))
    return fields


def friendly_error(stderr: str) -> str:
    text = stderr.lower()
    if "secrets were required" in text or "802-1x" in text or "psk" in text:
        return "wrong password?"
    if "no network with ssid" in text or "not found" in text:
        return "network not found (only 2.4 GHz networks work)"
    if "timed out" in text or "timeout" in text:
        return "it took too long to answer"
    return stderr.strip().splitlines()[-1] if stderr.strip() else "unknown error"


class NetworkManagerWifi:
    name = "networkmanager"

    def __init__(self, interface: str = "wlan0", run: Runner = run_nmcli,
                 sleep: Callable[[float], Awaitable[None]] = asyncio.sleep) -> None:
        self._ifname = interface
        self._run = run
        self._sleep = sleep

    async def _nmcli(self, *args: str, timeout: float = 15, check: bool = True) -> str:
        code, out, err = await self._run(list(args), timeout)
        if code != 0 and check:
            raise WifiError(friendly_error(err))
        return out

    async def status(self) -> LinkStatus:
        out = await self._nmcli("-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device", "status")
        for line in out.splitlines():
            fields = split_terse(line)
            if len(fields) < 4 or fields[0] != self._ifname:
                continue
            state, connection = fields[2], fields[3]
            if not state.startswith("connected"):
                return LinkStatus(connected=False, ssid=None)
            if connection == HOTSPOT_CONNECTION:
                return LinkStatus(connected=True, ssid=None, hotspot=True)
            ssid = (await self._nmcli("-g", "802-11-wireless.ssid", "connection", "show",
                                      "id", connection, check=False)).strip()
            return LinkStatus(connected=True, ssid=ssid or connection)
        raise WifiError(f"no WiFi device called {self._ifname}")

    async def scan(self) -> list[Network]:
        out = await self._nmcli("-t", "-f", "SSID,SIGNAL,SECURITY", "device", "wifi", "list",
                                "ifname", self._ifname, "--rescan", "yes", timeout=30)
        networks = []
        for line in out.splitlines():
            fields = split_terse(line)
            if len(fields) < 3:
                continue
            ssid, signal, security = fields[0], fields[1], fields[2]
            networks.append(Network(
                ssid=ssid, signal=int(signal) if signal.isdigit() else None,
                secure=security.strip() not in ("", "--")))
        return tidy_networks(networks)

    async def start_hotspot(self, ssid: str, password: str | None) -> None:
        await self._nmcli("connection", "delete", "id", HOTSPOT_CONNECTION, check=False)
        args = ["connection", "add", "type", "wifi", "ifname", self._ifname,
                "con-name", HOTSPOT_CONNECTION, "autoconnect", "no", "ssid", ssid,
                "802-11-wireless.mode", "ap", "802-11-wireless.band", "bg",
                "ipv4.method", "shared", "ipv4.addresses", f"{PORTAL_IP}/24",
                "ipv6.method", "disabled"]
        if password:
            args += ["wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", password]
        await self._nmcli(*args)
        await self._nmcli("--wait", "30", "connection", "up", "id", HOTSPOT_CONNECTION,
                          timeout=40)
        log.info("setup network %r is up", ssid)

    async def stop_hotspot(self) -> None:
        await self._nmcli("connection", "down", "id", HOTSPOT_CONNECTION, check=False)
        # Deleted, not just down, so it can never be picked as a "known network".
        await self._nmcli("connection", "delete", "id", HOTSPOT_CONNECTION, check=False)

    async def join(self, ssid: str, password: str | None, timeout: float) -> None:
        name = JOINED_PREFIX + ssid
        await self._nmcli("connection", "delete", "id", name, check=False)
        # A fresh scan first: the list goes stale while the setup network is up.
        await self._nmcli("device", "wifi", "rescan", "ifname", self._ifname, check=False)
        await self._sleep(4)
        args = ["connection", "add", "type", "wifi", "ifname", self._ifname,
                "con-name", name, "autoconnect", "yes", "ssid", ssid]
        if password:
            args += ["wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", password]
        await self._nmcli(*args)
        try:
            await self._nmcli("--wait", str(round(timeout)), "connection", "up", "id", name,
                              timeout=timeout + 10)
        except WifiError:
            await self._nmcli("connection", "delete", "id", name, check=False)
            raise
        log.info("joined %r", ssid)

    async def reconnect_known(self, timeout: float) -> bool:
        await self._nmcli("device", "wifi", "rescan", "ifname", self._ifname, check=False)
        await self._sleep(4)
        code, _, err = await self._run(
            ["--wait", str(round(timeout)), "device", "connect", self._ifname], timeout + 10)
        if code != 0:
            log.info("no saved network in range (%s)", friendly_error(err))
            return False
        link = await self.status()
        return link.connected and not link.hotspot
