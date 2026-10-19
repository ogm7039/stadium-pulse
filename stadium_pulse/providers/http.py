"""Shared HTTP plumbing for live providers: one JSON GET with failures mapped
onto the provider error types the orchestrator understands."""

from __future__ import annotations

from typing import Any

import httpx

from stadium_pulse import __version__
from stadium_pulse.providers.base import (
    GameNotFoundError,
    ProviderDataError,
    ProviderUnavailableError,
)

USER_AGENT = f"stadium-pulse/{__version__} (personal scoreboard)"


class JsonApi:
    def __init__(
        self,
        name: str,
        base_url: str,
        *,
        timeout: float,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._name = name
        self._base_url = base_url.rstrip("/")
        self._client = client or httpx.AsyncClient(
            timeout=timeout, follow_redirects=True, headers={"User-Agent": USER_AGENT})

    async def get(self, path: str, params: dict[str, str] | None = None) -> Any:
        try:
            response = await self._client.get(self._base_url + path, params=params)
        except httpx.TimeoutException as exc:
            raise ProviderUnavailableError(f"{self._name}: request timed out ({path})") from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError(
                f"{self._name}: network error ({type(exc).__name__})") from exc
        status = response.status_code
        if status == 404:
            raise GameNotFoundError(f"{self._name}: not found ({path})")
        if status == 429 or status >= 500:
            raise ProviderUnavailableError(f"{self._name}: HTTP {status} ({path})")
        if status >= 400:
            # Our request is wrong; retrying won't help.
            raise ProviderDataError(f"{self._name}: HTTP {status} ({path})")
        try:
            return response.json()
        except ValueError as exc:
            raise ProviderDataError(f"{self._name}: response is not JSON ({path})") from exc

    async def close(self) -> None:
        await self._client.aclose()
