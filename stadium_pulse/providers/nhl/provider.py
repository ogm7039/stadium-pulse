"""Live NHL data from the NHL web API (api-web.nhle.com).

Unofficial and undocumented (it backs nhl.com); no key needed. Polled at the
configured interval, score only (see ``parse.py``).
"""

from __future__ import annotations

from datetime import timedelta

import httpx

from stadium_pulse.core.clock import Clock
from stadium_pulse.models import DataSource, Game, Sport
from stadium_pulse.providers.base import GameNotFoundError
from stadium_pulse.providers.http import JsonApi
from stadium_pulse.providers.nhl.parse import parse_landing, parse_schedule

BASE_URL = "https://api-web.nhle.com"


def schedule_path(start: str) -> str:
    return f"/v1/schedule/{start}"


def landing_path(game_id: str) -> str:
    return f"/v1/gamecenter/{game_id}/landing"


class NhlWebProvider:
    sport = Sport.NHL
    source = DataSource.LIVE

    def __init__(
        self,
        clock: Clock,
        *,
        timeout: float = 8.0,
        client: httpx.AsyncClient | None = None,
        base_url: str = BASE_URL,
    ) -> None:
        self._clock = clock
        self._api = JsonApi("nhl", base_url, timeout=timeout, client=client)

    async def list_games(self) -> list[Game]:
        # One call returns a week of games from the given date: yesterday
        # (for recent finals) through five days ahead. Dates are local game
        # dates; starting a day back from UTC covers every North American zone.
        start = self._clock.now().date() - timedelta(days=1)
        payload = await self._api.get(schedule_path(start.isoformat()))
        return parse_schedule(payload, self._clock.now())

    async def get_game(self, game_id: str) -> Game:
        if not game_id.isdigit():
            raise GameNotFoundError(f"nhl: {game_id!r} is not an NHL game id")
        payload = await self._api.get(landing_path(game_id))
        return parse_landing(payload, self._clock.now())

    async def close(self) -> None:
        await self._api.close()
