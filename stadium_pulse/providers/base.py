"""Provider interface: anything that can supply normalized games for one sport."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from stadium_pulse.models import DataSource, Game, Sport


class ProviderError(Exception):
    """Base class for provider failures. Never let these crash the app."""


class ProviderUnavailableError(ProviderError):
    """Network failure, timeout, HTTP 5xx, rate limiting, simulated outage."""


class ProviderDataError(ProviderError):
    """The provider answered, but the payload could not be understood."""


class GameNotFoundError(ProviderError):
    pass


@runtime_checkable
class GameProvider(Protocol):
    sport: Sport
    source: DataSource

    async def list_games(self) -> list[Game]:
        """Games in the provider's current window (roughly yesterday..next week)."""
        ...

    async def get_game(self, game_id: str) -> Game:
        """Full, current state of one game."""
        ...

    async def close(self) -> None: ...
