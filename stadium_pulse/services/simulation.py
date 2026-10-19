"""Simulation controls for mock providers (manual stepping, autoplay, outages)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Mapping

from stadium_pulse.models import Sport
from stadium_pulse.providers.base import GameProvider
from stadium_pulse.providers.mock import MockProvider, SimStep

log = logging.getLogger(__name__)


class SimulationUnavailableError(Exception):
    pass


class SimulationService:
    def __init__(
        self,
        providers: Mapping[Sport, GameProvider],
        on_change: Callable[[], None],
        autoplay: bool,
        interval: float,
    ) -> None:
        self._mocks = {s: p for s, p in providers.items() if isinstance(p, MockProvider)}
        self._on_change = on_change
        self.autoplay = autoplay
        self.interval = interval

    @property
    def enabled(self) -> bool:
        return bool(self._mocks)

    def sports(self) -> list[Sport]:
        return list(self._mocks)

    def provider(self, sport: Sport) -> MockProvider:
        try:
            return self._mocks[sport]
        except KeyError as exc:
            raise SimulationUnavailableError(f"{sport} is not using the mock provider") from exc

    def advance(self, sport: Sport, game_id: str) -> SimStep:
        step = self.provider(sport).advance(game_id)
        self._on_change()
        return step

    def reset(self, sport: Sport, game_id: str) -> SimStep:
        step = self.provider(sport).reset(game_id)
        self._on_change()
        return step

    def set_outage(self, sport: Sport, enabled: bool) -> None:
        self.provider(sport).set_outage(enabled)
        self._on_change()

    def set_autoplay(self, enabled: bool, interval: float | None = None) -> None:
        self.autoplay = enabled
        if interval is not None:
            self.interval = interval

    def status(self) -> dict[str, object]:
        return {
            "enabled": self.enabled,
            "autoplay": self.autoplay,
            "interval": self.interval,
            "sports": {
                sport: {
                    "outage": p.outage,
                    "games": {gid: p.step_info(gid).__dict__ for gid in p.game_ids()},
                }
                for sport, p in self._mocks.items()
            },
        }

    async def run_autoplay(self) -> None:
        while True:
            await asyncio.sleep(self.interval)
            if not self.autoplay:
                continue
            stepped = [s for p in self._mocks.values() for s in p.advance_live_games()]
            if stepped:
                self._on_change()
