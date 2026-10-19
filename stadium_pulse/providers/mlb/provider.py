"""Live MLB data from the MLB Stats API (statsapi.mlb.com).

Unofficial and undocumented, but long-standing and free; MLB's terms limit it
to personal, non-commercial use, which fits this project. No key needed.

Requests use the API's ``fields`` filter so a Pi Zero polls ~26 KB per game
update instead of the ~780 KB full feed.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

import httpx

from stadium_pulse import __version__
from stadium_pulse.core.clock import Clock
from stadium_pulse.models import DataSource, Game, Sport
from stadium_pulse.providers.base import (
    GameNotFoundError,
    ProviderDataError,
    ProviderUnavailableError,
)
from stadium_pulse.providers.mlb.parse import parse_feed, parse_schedule

log = logging.getLogger(__name__)

BASE_URL = "https://statsapi.mlb.com/api"

_STATUS_FIELDS = "status,abstractGameState,codedGameState,detailedState,statusCode"
_TEAM_FIELDS = "teams,away,home,team,id,name,abbreviation"
_LINESCORE_FIELDS = (
    "linescore,currentInning,inningState,inningHalf,isTopInning,runs,balls,strikes,outs,"
    "offense,first,second,third,batter,fullName,defense,pitcher"
)
SCHEDULE_FIELDS = ",".join([
    "dates,games,gamePk,gameDate,rescheduleDate,score",
    _STATUS_FIELDS, _TEAM_FIELDS, _LINESCORE_FIELDS,
])
FEED_FIELDS = ",".join([
    "gamePk,gameData,datetime,dateTime,liveData",
    _STATUS_FIELDS, _TEAM_FIELDS, _LINESCORE_FIELDS,
    "plays,scoringPlays,allPlays,result,eventType,description,awayScore,homeScore,"
    "about,atBatIndex,inning,isComplete",
])


def schedule_params(start: str, end: str) -> dict[str, str]:
    return {"sportId": "1", "startDate": start, "endDate": end,
            "hydrate": "linescore,team", "fields": SCHEDULE_FIELDS}


def feed_path(game_pk: str) -> str:
    return f"/v1.1/game/{game_pk}/feed/live"


class MlbStatsProvider:
    sport = Sport.MLB
    source = DataSource.LIVE

    def __init__(
        self,
        clock: Clock,
        *,
        timeout: float = 8.0,
        client: httpx.AsyncClient | None = None,
        base_url: str = BASE_URL,
        days_back: int = 1,
        days_ahead: int = 7,
    ) -> None:
        self._clock = clock
        self._client = client or httpx.AsyncClient(
            timeout=timeout,
            headers={"User-Agent": f"stadium-pulse/{__version__} (personal scoreboard)"},
        )
        self._base_url = base_url.rstrip("/")
        self._days_back = days_back
        self._days_ahead = days_ahead

    async def list_games(self) -> list[Game]:
        # The schedule filters on the game's local "official date"; a day of
        # slack either side of today's UTC date covers every US time zone.
        today = self._clock.now().date()
        start = today - timedelta(days=self._days_back)
        end = today + timedelta(days=self._days_ahead)
        payload = await self._get("/v1/schedule", schedule_params(start.isoformat(), end.isoformat()))
        return parse_schedule(payload, self._clock.now())

    async def get_game(self, game_id: str) -> Game:
        if not game_id.isdigit():
            raise GameNotFoundError(f"mlb: {game_id!r} is not an MLB game id")
        payload = await self._get(feed_path(game_id), {"fields": FEED_FIELDS})
        return parse_feed(payload, self._clock.now())

    async def close(self) -> None:
        await self._client.aclose()

    async def _get(self, path: str, params: dict[str, str]) -> Any:
        url = self._base_url + path
        try:
            response = await self._client.get(url, params=params)
        except httpx.TimeoutException as exc:
            raise ProviderUnavailableError(f"mlb: request timed out ({path})") from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError(f"mlb: network error ({type(exc).__name__})") from exc
        status = response.status_code
        if status == 404:
            raise GameNotFoundError(f"mlb: not found ({path})")
        if status == 429 or status >= 500:
            raise ProviderUnavailableError(f"mlb: HTTP {status} ({path})")
        if status >= 400:
            # Our request is wrong (e.g. a bad fields list); retrying won't help.
            raise ProviderDataError(f"mlb: HTTP {status} ({path})")
        try:
            return response.json()
        except ValueError as exc:
            raise ProviderDataError(f"mlb: response is not JSON ({path})") from exc
