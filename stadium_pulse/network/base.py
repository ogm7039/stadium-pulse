"""WiFi backends: what the setup service needs from the operating system.

The service (``network/service.py``) decides *when* to start the setup network or
join another one; a backend only does it. ``nmcli.py`` talks to NetworkManager on
the Pi, ``simulated.py`` pretends, for the browser simulator and the tests.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

# The box's own address on its setup network. NetworkManager's "shared" mode
# hands out 10.42.0.x addresses and answers DNS there.
PORTAL_IP = "10.42.0.1"


class WifiError(Exception):
    """A WiFi operation failed; the message is fit to show to the person setting up."""


@dataclass(frozen=True)
class Network:
    ssid: str
    signal: int | None  # 0..100, None = unknown
    secure: bool


@dataclass(frozen=True)
class LinkStatus:
    connected: bool  # joined some network (the setup network counts, see hotspot)
    ssid: str | None
    hotspot: bool = False  # the setup network is what's up


class WifiBackend(Protocol):
    name: str

    async def status(self) -> LinkStatus: ...

    async def scan(self) -> list[Network]:
        """Networks in range, best signal first. Can't run while the setup network is up."""
        ...

    async def start_hotspot(self, ssid: str, password: str | None) -> None: ...

    async def stop_hotspot(self) -> None: ...

    async def join(self, ssid: str, password: str | None, timeout: float) -> None:
        """Join and remember a network; raise WifiError (and forget it) if that fails."""
        ...

    async def reconnect_known(self, timeout: float) -> bool:
        """Try the networks already saved on the box. True if one worked."""
        ...


def tidy_networks(networks: list[Network], exclude: str | None = None) -> list[Network]:
    """One entry per name (the strongest), hidden networks dropped, best first."""
    best: dict[str, Network] = {}
    for net in networks:
        if not net.ssid or net.ssid == exclude:
            continue
        old = best.get(net.ssid)
        if old is None or (net.signal or 0) > (old.signal or 0):
            best[net.ssid] = net
    return sorted(best.values(), key=lambda n: (-(n.signal or 0), n.ssid.lower()))
