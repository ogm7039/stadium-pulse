"""Pretend WiFi for the browser simulator and tests.

The "router" can be switched off from the web UI to watch the setup flow. Every
secured network's password is ``password``.
"""

from __future__ import annotations

from stadium_pulse.network.base import LinkStatus, Network, WifiError

PASSWORD = "password"

NEARBY = [
    Network("Home WiFi", 82, True),
    Network("Neighbors", 55, True),
    Network("Coffee Shop Guest", 30, False),
]


class SimulatedWifi:
    name = "simulator"

    def __init__(self, known: str | None = "Home WiFi") -> None:
        self.router_on = True  # the network the box knows is in range
        self.known = {known} if known else set()
        self.joined: str | None = known
        self.hotspot: str | None = None

    async def status(self) -> LinkStatus:
        if self.hotspot:
            return LinkStatus(connected=True, ssid=None, hotspot=True)
        if self.joined and self._in_range(self.joined):
            return LinkStatus(connected=True, ssid=self.joined)
        return LinkStatus(connected=False, ssid=None)

    async def scan(self) -> list[Network]:
        if self.hotspot:
            raise WifiError("can't scan while the setup network is up")
        return [n for n in NEARBY if self._in_range(n.ssid)]

    async def start_hotspot(self, ssid: str, password: str | None) -> None:
        self.hotspot = ssid

    async def stop_hotspot(self) -> None:
        self.hotspot = None

    async def join(self, ssid: str, password: str | None, timeout: float) -> None:
        network = next((n for n in NEARBY if n.ssid == ssid and self._in_range(ssid)), None)
        if network is None:
            raise WifiError("network not found (only 2.4 GHz networks work)")
        if network.secure and password != PASSWORD:
            raise WifiError("wrong password?")
        self.known.add(ssid)
        self.joined = ssid

    async def reconnect_known(self, timeout: float) -> bool:
        for ssid in self.known:
            if self._in_range(ssid):
                self.joined = ssid
                return True
        return False

    def _in_range(self, ssid: str) -> bool:
        # Switching the "router" off takes the known home network away.
        return self.router_on or ssid not in ("Home WiFi",)
