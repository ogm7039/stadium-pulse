"""WiFi setup for boxes given away as gifts.

The box can't know the recipient's WiFi in advance, so when it has been off the
network for ``offline_grace_seconds`` it starts its own open network (the *setup
network*, "Stadium Pulse Setup"). The screen tells the recipient to join it from a
phone; the phone opens the setup page (``web/setup.html``) where they pick their
WiFi and type its password.

* A wrong password brings the setup network back with the reason on the page and
  the screen.
* While the setup network is up the box can't use other networks, so every
  ``retry_minutes`` it takes the setup network down for a moment and tries the
  networks it already knows (a router that was slower to restart than the box).
  It doesn't do that while someone is using the setup page.

``tick()`` runs every few seconds from the runtime; it is the only place that
changes the WiFi, so the steps never overlap.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any

from stadium_pulse.config import WifiConfig
from stadium_pulse.core.clock import Clock
from stadium_pulse.network.base import Network, WifiBackend, WifiError, tidy_networks

log = logging.getLogger(__name__)

JOIN_TIMEOUT_SECONDS = 45.0
RECONNECT_TIMEOUT_SECONDS = 40.0
JOIN_DELAY_SECONDS = 2.0  # lets the page get its answer before the setup network goes
CONNECTED_NOTICE_SECONDS = 15.0
CHECK_ONLINE_SECONDS = 15.0  # nmcli is slow to start on a Pi Zero: don't ask too often
CHECK_OFFLINE_SECONDS = 5.0


class WifiMode(StrEnum):
    STARTING = "starting"  # not checked yet
    ONLINE = "online"
    OFFLINE = "offline"  # waiting for the grace period before the setup network
    SETUP = "setup"  # the setup network is up
    JOINING = "joining"  # trying the network picked on the setup page
    RETRYING = "retrying"  # trying the saved networks again


class SetupNotActiveError(Exception):
    pass


class WifiService:
    def __init__(self, backend: WifiBackend, config: WifiConfig, clock: Clock,
                 on_change: Callable[[], None] = lambda: None) -> None:
        self.backend = backend
        self.config = config
        self._clock = clock
        self._on_change = on_change
        self.mode = WifiMode.STARTING
        self.ssid: str | None = None  # the network it's on
        self.error: str | None = None  # last failed join, shown on the page and screen
        self.networks: list[Network] = []  # from the last scan
        self.ever_online = False
        self.connected_at: datetime | None = None  # just joined from the setup page
        self._offline_since: datetime | None = None
        self._setup_since: datetime | None = None
        self._page_seen: datetime | None = None
        self._next_check: datetime | None = None
        self._join: tuple[str, str | None, datetime] | None = None
        self._setup_requested = False

    # -- requests (API) ---------------------------------------------------------
    def request_join(self, ssid: str, password: str | None) -> None:
        if self.mode is not WifiMode.SETUP:
            raise SetupNotActiveError("WiFi setup isn't running")
        self._join = (ssid, password or None, self._clock.now())
        self.page_seen()

    def request_setup(self) -> None:
        """Start the setup network now instead of waiting for the grace period."""
        self._setup_requested = True
        self._next_check = None

    def page_seen(self) -> None:
        """Someone has the setup page open: don't pull the network from under them."""
        self._page_seen = self._clock.now()

    @property
    def setup_active(self) -> bool:
        return self.mode in (WifiMode.SETUP, WifiMode.JOINING)

    @property
    def joining_ssid(self) -> str | None:
        return self._join[0] if self._join else None

    def status(self) -> dict[str, Any]:
        joining = self.joining_ssid
        extra = {}
        router_on = getattr(self.backend, "router_on", None)  # the simulator's pretend router
        if router_on is not None:
            extra["router_on"] = router_on
        return {
            **extra,
            "backend": self.backend.name,
            "mode": self.mode.value,
            "ssid": self.ssid,
            "joining": joining,
            "error": self.error,
            "setup_ssid": self.config.setup_ssid,
            "setup_secured": self.config.setup_password is not None,
            "networks": [n.__dict__ for n in self.networks],
        }

    # -- the loop ---------------------------------------------------------------
    async def tick(self) -> None:
        now = self._clock.now()
        if self.mode is WifiMode.SETUP:
            await self._tick_setup(now)
            return
        if self._setup_requested:
            self._setup_requested = False
            await self._start_setup()
            return
        if self._next_check is not None and now < self._next_check:
            return
        try:
            link = await self.backend.status()
        except WifiError as exc:
            log.warning("can't read the WiFi status: %s", exc)
            self._next_check = now + timedelta(seconds=CHECK_OFFLINE_SECONDS)
            return
        if link.hotspot:  # e.g. the app restarted during setup
            self._enter_setup(now)
        elif link.connected:
            self._online(link.ssid)
            self._next_check = now + timedelta(seconds=CHECK_ONLINE_SECONDS)
        else:
            if self._offline_since is None:
                self._offline_since = now
                log.info("WiFi is down")
            self._set_mode(WifiMode.OFFLINE)
            self._next_check = now + timedelta(seconds=CHECK_OFFLINE_SECONDS)
            if now - self._offline_since >= timedelta(seconds=self.config.offline_grace_seconds):
                await self._start_setup()

    async def _tick_setup(self, now: datetime) -> None:
        if self._join is not None:
            if (now - self._join[2]).total_seconds() >= JOIN_DELAY_SECONDS:
                await self._do_join()
            return
        quiet_since = max(t for t in (self._setup_since, self._page_seen) if t is not None)
        if now - quiet_since >= timedelta(minutes=self.config.retry_minutes):
            await self._retry_known()

    # -- steps --------------------------------------------------------------------
    async def _start_setup(self) -> None:
        try:
            self.networks = tidy_networks(await self.backend.scan(),
                                          exclude=self.config.setup_ssid)
        except WifiError as exc:
            log.warning("WiFi scan failed: %s", exc)
        try:
            await self.backend.start_hotspot(self.config.setup_ssid, self.config.setup_password)
        except WifiError as exc:
            log.error("could not start the setup network: %s", exc)
            self._offline_since = self._clock.now()  # try again after another grace period
            self._set_mode(WifiMode.OFFLINE)
            return
        log.info("WiFi setup network %r started", self.config.setup_ssid)
        self._enter_setup(self._clock.now())

    def _enter_setup(self, now: datetime) -> None:
        self._setup_since = now
        self.ssid = None
        self._set_mode(WifiMode.SETUP)

    async def _do_join(self) -> None:
        assert self._join is not None
        ssid, password, _ = self._join
        self._set_mode(WifiMode.JOINING)
        try:
            await self.backend.stop_hotspot()
            await self.backend.join(ssid, password, JOIN_TIMEOUT_SECONDS)
        except WifiError as exc:
            log.warning("could not join %r: %s", ssid, exc)
            self.error = f"Couldn't join {ssid}: {exc}"
            self._join = None
            await self._start_setup()
            return
        self._join = None
        self.connected_at = self._clock.now()
        self._online(ssid)

    async def _retry_known(self) -> None:
        self._set_mode(WifiMode.RETRYING)
        await self.backend.stop_hotspot()
        try:
            ok = await self.backend.reconnect_known(RECONNECT_TIMEOUT_SECONDS)
        except WifiError as exc:
            log.warning("reconnecting failed: %s", exc)
            ok = False
        if ok:
            link = await self.backend.status()
            self._online(link.ssid)
        else:
            await self._start_setup()

    def _online(self, ssid: str | None) -> None:
        changed = self.mode is not WifiMode.ONLINE or ssid != self.ssid
        if changed:
            log.info("WiFi connected: %s", ssid)
        self.ssid = ssid
        self.error = None
        self.ever_online = True
        self._offline_since = None
        self._next_check = self._clock.now() + timedelta(seconds=CHECK_ONLINE_SECONDS)
        self._set_mode(WifiMode.ONLINE, force=changed)

    def _set_mode(self, mode: WifiMode, force: bool = False) -> None:
        if mode is self.mode and not force:
            return
        self.mode = mode
        self._on_change()

    # -- what the screen says -----------------------------------------------------
    def just_connected(self) -> bool:
        return (self.mode is WifiMode.ONLINE and self.connected_at is not None
                and (self._clock.now() - self.connected_at).total_seconds()
                < CONNECTED_NOTICE_SECONDS)
