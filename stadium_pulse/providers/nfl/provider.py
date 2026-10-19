"""Live NFL data from ESPN's site API (site.api.espn.com).

Unofficial and undocumented (it backs espn.com); no key needed. Polled at the
configured interval, score only (see ``parse.py``).

The shown game is polled through that day's scoreboard (``?dates=YYYYMMDD``,
4-17 KB compressed), which carries the live situation; the per-game
``summary`` endpoint has more but is ~57 KB compressed.
"""

from __future__ import annotations

from datetime import date
from zoneinfo import ZoneInfo

import httpx

from stadium_pulse.core.clock import Clock
from stadium_pulse.models import DataSource, Game, Sport
from stadium_pulse.providers.base import GameNotFoundError
from stadium_pulse.providers.http import JsonApi
from stadium_pulse.providers.nfl.parse import find_event, parse_scoreboard

BASE_URL = "https://site.api.espn.com/apis/site/v2/sports/football/nfl"
SCOREBOARD = "/scoreboard"
# ESPN's ``dates`` parameter means the US Eastern calendar date (a Monday
# night game at 00:15 UTC Tuesday is listed under Monday).
EASTERN = ZoneInfo("America/New_York")


class EspnNflProvider:
    sport = Sport.NFL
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
        self._api = JsonApi("nfl", base_url, timeout=timeout, client=client)
        self._game_dates: dict[str, date] = {}

    async def list_games(self) -> list[Game]:
        # Without parameters ESPN returns the current week (Thursday to Monday).
        games = parse_scoreboard(await self._api.get(SCOREBOARD), self._clock.now())
        self._remember(games)
        return games

    async def get_game(self, game_id: str) -> Game:
        if not game_id.isdigit():
            raise GameNotFoundError(f"nfl: {game_id!r} is not an ESPN event id")
        if game_id not in self._game_dates:
            await self.list_games()
        game_date = self._game_dates.get(game_id)
        if game_date is None:
            raise GameNotFoundError(f"nfl: event {game_id} is not in the current week")
        payload = await self._api.get(SCOREBOARD, {"dates": game_date.strftime("%Y%m%d")})
        game = find_event(payload, game_id, self._clock.now())
        if game is None:
            raise GameNotFoundError(f"nfl: event {game_id} missing from {game_date} scoreboard")
        return game

    async def close(self) -> None:
        await self._api.close()

    def _remember(self, games: list[Game]) -> None:
        for game in games:
            self._game_dates[game.id] = game.scheduled_start.astimezone(EASTERN).date()
