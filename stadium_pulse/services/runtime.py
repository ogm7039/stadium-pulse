"""Composition root: builds and runs every component for one device."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from datetime import timedelta, tzinfo
from typing import Any
from zoneinfo import ZoneInfo

from stadium_pulse import __version__
from stadium_pulse.config import AppConfig
from stadium_pulse.core.clock import Clock, SystemClock
from stadium_pulse.core.event_bus import EventBus
from stadium_pulse.core.events import Event
from stadium_pulse.core.game_selection import Selection
from stadium_pulse.core.orchestrator import GameService, GameView
from stadium_pulse.core.persistence import JsonStore
from stadium_pulse.display.base import DisplayController, DisplaySink
from stadium_pulse.display.browser_simulator import SimulatorSink
from stadium_pulse.display.logos import LogoStore
from stadium_pulse.display.board import RenderSettings
from stadium_pulse.lighting.base import LightingController, LightingFrame, LightingOutput
from stadium_pulse.lighting.outputs import SimulatedLightingOutput, SpiLightingOutput
from stadium_pulse.lighting.score_light import ScoreLight
from stadium_pulse.models import Sport
from stadium_pulse.network.base import WifiBackend
from stadium_pulse.network.notice import wifi_notice
from stadium_pulse.network.service import WifiService
from stadium_pulse.providers.base import GameProvider
from stadium_pulse.providers.mlb import MlbStatsProvider
from stadium_pulse.providers.nfl import EspnNflProvider
from stadium_pulse.providers.nhl import NhlWebProvider
from stadium_pulse.providers.mock import default_mock_provider
from stadium_pulse.services.hub import Hub
from stadium_pulse.services.settings import SettingsService
from stadium_pulse.services.simulation import SimulationService
from stadium_pulse.sports.registry import default_rules

log = logging.getLogger(__name__)

LIGHTING_TICK_SECONDS = 0.05
WIFI_TICK_SECONDS = 2.0  # the service itself decides how often to ask the system


LIVE_PROVIDERS = {
    Sport.MLB: MlbStatsProvider,
    Sport.NHL: NhlWebProvider,
    Sport.NFL: EspnNflProvider,
}


def build_providers(config: AppConfig, clock: Clock) -> dict[Sport, GameProvider]:
    providers: dict[Sport, GameProvider] = {}
    for sport_cfg in config.sports:
        if sport_cfg.provider == "mock":
            providers[sport_cfg.sport] = default_mock_provider(sport_cfg.sport, clock)
        else:
            live = LIVE_PROVIDERS[sport_cfg.sport]
            providers[sport_cfg.sport] = live(clock, timeout=config.polling.request_timeout_seconds)
    return providers


def build_display_sink(config: AppConfig) -> DisplaySink:
    if config.display.backend == "simulator":
        return SimulatorSink()
    from stadium_pulse.display.hdmi import HdmiSink  # pygame is imported lazily inside

    return HdmiSink(rotation=config.display.rotation)


def build_lighting_output(config: AppConfig) -> LightingOutput:
    if config.lighting.backend == "simulator":
        return SimulatedLightingOutput()
    return SpiLightingOutput()


def build_wifi_backend(config: AppConfig) -> WifiBackend | None:
    if config.wifi.backend == "none":
        return None
    if config.wifi.backend == "simulator":
        from stadium_pulse.network.simulated import SimulatedWifi

        return SimulatedWifi()
    from stadium_pulse.network.nmcli import NetworkManagerWifi

    return NetworkManagerWifi(config.wifi.interface)


class Runtime:
    def __init__(
        self,
        config: AppConfig,
        clock: Clock | None = None,
        providers: Mapping[Sport, GameProvider] | None = None,
    ) -> None:
        self.config = config
        self.clock = clock or SystemClock()
        self.started_monotonic = time.monotonic()
        state_dir = config.state_dir
        self.settings = SettingsService(config, state_dir / "settings.json")
        self._selection_store = JsonStore(state_dir / "selection.json", Selection)
        self.providers = dict(providers) if providers is not None else build_providers(config, self.clock)
        self.bus = EventBus()
        self.hub = Hub()

        self.games = GameService(
            providers=self.providers,
            sport_order=config.sport_order,
            rules=default_rules(),
            bus=self.bus,
            clock=self.clock,
            polling=config.polling,
            selection=self._selection_store.load(Selection()),
            favorites=lambda: self.settings.current.favorite_teams,
            final_hold=timedelta(minutes=config.selection.final_hold_minutes),
        )
        backend = build_wifi_backend(config)
        self.wifi = (WifiService(backend, config.wifi, self.clock, on_change=self.publish_state)
                     if backend is not None else None)
        self.tz: tzinfo | None = ZoneInfo(config.device.timezone) if config.device.timezone else None

        self.display_sink = build_display_sink(config)
        self.logos = LogoStore(state_dir / "logos", self.clock) if config.display.logos else None
        logos = self.logos
        self.display = DisplayController(
            self.display_sink,
            self.clock,
            settings=self._render_settings,
            brightness=lambda: self.settings.current.brightness,
            logos=logos.get if logos else None,
            logos_version=(lambda: logos.version) if logos else (lambda: None),
            notice=self._screen_notice,
        )
        self.lighting = LightingController(
            ScoreLight(self.clock, favorites=lambda: self.settings.current.favorite_teams),
            build_lighting_output(config), self.clock)
        self.simulation = SimulationService(
            self.providers,
            on_change=lambda: self.games.wake(refresh_catalog=True),
            autoplay=config.simulation.autoplay,
            interval=config.simulation.autoplay_interval_seconds,
        )

        self.games.add_listener(self._on_view)
        self.bus.subscribe(self._on_event)
        if isinstance(self.display_sink, SimulatorSink):
            self.display_sink.add_listener(self.hub.publish)
        if isinstance(self.lighting.output, SimulatedLightingOutput):
            self.lighting.output.add_listener(self._publish_lighting)
        self._tasks: list[asyncio.Task[None]] = []

    # -- lifecycle --------------------------------------------------------
    async def start(self) -> None:
        log.info("starting %s v%s (display=%s, lighting=%s)",
                 self.config.device.name, __version__,
                 self.display_sink.name, self.lighting.output.name)
        self._tasks = [
            asyncio.create_task(self.games.run(), name="game-service"),
            asyncio.create_task(self._display_loop(), name="display-loop"),
            asyncio.create_task(self._lighting_loop(), name="lighting-loop"),
        ]
        if self.simulation.enabled:
            self._tasks.append(asyncio.create_task(self.simulation.run_autoplay(), name="autoplay"))
        if self.logos is not None:
            self._tasks.append(asyncio.create_task(self._logo_loop(), name="logos"))
        if self.wifi is not None:
            self._tasks.append(asyncio.create_task(
                self._every(WIFI_TICK_SECONDS, self.wifi.tick, "wifi"), name="wifi"))

    async def stop(self) -> None:
        log.info("shutting down")
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self._tasks = []
        await self.display.clear()
        await self.lighting.all_off()
        for provider in self.providers.values():
            with contextlib.suppress(Exception):
                await provider.close()
        if self.logos is not None:
            await self.logos.close()
        await self.display_sink.close()
        await self.lighting.output.close()

    def task_health(self) -> dict[str, str]:
        out = {}
        for task in self._tasks:
            if not task.done():
                out[task.get_name()] = "running"
            elif task.cancelled():
                out[task.get_name()] = "cancelled"
            else:
                out[task.get_name()] = f"crashed: {task.exception()!r}"
        return out

    # -- actions ------------------------------------------------------------
    def select(self, selection: Selection) -> None:
        self._selection_store.save(selection)
        self.games.set_selection(selection)

    def publish_state(self) -> None:
        self.hub.publish({"type": "state", "data": self.state()})

    # -- state for the UI -------------------------------------------------
    def state(self) -> dict[str, Any]:
        view = self.games.view()
        catalog = self.games.catalog()
        health = self.games.catalog_health()
        return {
            "device": {
                "name": self.config.device.name,
                "sports": self.config.sport_order,
                "version": __version__,
            },
            "selection": self.games.selection.model_dump(mode="json"),
            "view": view.model_dump(mode="json"),
            "catalog": {
                sport: {
                    "health": health[sport].model_dump(mode="json"),
                    "games": [g.model_dump(mode="json", include={
                        "id", "sport", "home", "away", "home_score", "away_score", "status",
                        "status_detail", "scheduled_start", "source"}) for g in games],
                }
                for sport, games in catalog.items()
            },
            "lighting": {
                "channels": [c.__dict__ for c in self.lighting.director.channels],
                "effects": self.lighting.director.effects(),
                "frame": self.lighting.latest.to_json(),
                "error": self.lighting.last_error,
            },
            "display": {"backend": self.display_sink.name, "error": self.display.last_error},
            "events": [e.model_dump(mode="json") for e in reversed(self.bus.recent())][:25],
            "simulation": self.simulation.status(),
            "settings": self.settings.current.model_dump(mode="json"),
            "auth_required": self.config.admin_token is not None,
            "wifi": self.wifi.status() if self.wifi is not None else None,
        }

    # -- internals --------------------------------------------------------
    def _render_settings(self) -> RenderSettings:
        tz = self.tz or self.clock.now().astimezone().tzinfo
        assert tz is not None
        return RenderSettings(tz=tz)

    def _screen_notice(self):  # noqa: ANN202
        return wifi_notice(self.wifi) if self.wifi is not None else None

    def _on_view(self, view: GameView) -> None:
        self.display.set_view(view)
        self.lighting.director.on_view(view)
        self.publish_state()

    def _on_event(self, event: Event) -> None:
        self.lighting.director.on_event(event)
        self.hub.publish({"type": "event", "data": event.model_dump(mode="json")})

    def _publish_lighting(self, frame: LightingFrame) -> None:
        self.hub.publish({"type": "lighting", "data": frame.to_json()})

    async def _logo_loop(self) -> None:
        assert self.logos is not None
        while True:
            try:
                await self.logos.fetch_wanted()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("logo download error")
            await asyncio.sleep(5)

    async def _display_loop(self) -> None:
        await self._every(1 / self.config.display.fps, self.display.tick, "display")

    async def _lighting_loop(self) -> None:
        # Its own loop, fast enough for the flashes, so a slow screen redraw (a
        # second or more on a Pi Zero W) never holds up the light.
        await self._every(LIGHTING_TICK_SECONDS, self.lighting.tick, "lighting")

    @staticmethod
    async def _every(period: float, tick: Callable[[], Awaitable[None]], what: str) -> None:
        while True:
            try:
                await tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("%s loop error", what)
            await asyncio.sleep(period)
