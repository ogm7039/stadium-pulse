"""Team logos for the score rows, from ESPN's logo CDN, cached on disk.

Logos sit straight on the team colour, so a row asks for ESPN's light- or
dark-background version to match. The renderer asks synchronously (``get``)
and never waits on the network: a logo that is not cached yet is queued,
``fetch_wanted`` downloads it in the background, and ``version`` changes so
the screen redraws with it. Until then
(or if it cannot be fetched) the row simply shows no logo.

Logos are the teams' trademarks; this is for a personal scoreboard.
URLs checked for all 32 NHL, 30 MLB and the NFL teams (Oct 2026).
"""

from __future__ import annotations

import io
import logging
from datetime import datetime, timedelta
from pathlib import Path

import httpx
from PIL import Image

from stadium_pulse.core.clock import Clock
from stadium_pulse.models import Sport, Team
from stadium_pulse.providers.http import USER_AGENT

log = logging.getLogger(__name__)

# "500" suits light backgrounds, "500-dark" dark ones (checked for every team).
URL = "https://a.espncdn.com/i/teamlogos/{league}/{variant}/{code}.png"
CACHED_SIZE = 240  # px; drawn at 120 px, x2 supersampling
RETRY_AFTER = timedelta(hours=6)

# League abbreviation -> ESPN's file name, where they differ from lowercase.
ESPN_CODES: dict[Sport, dict[str, str]] = {
    Sport.NHL: {"NJD": "nj", "SJS": "sj", "TBL": "tb", "LAK": "la", "UTA": "utah"},
    Sport.MLB: {"CWS": "chw", "AZ": "ari"},
    Sport.NFL: {},  # NFL data already comes from ESPN
}


def logo_url(sport: Sport, team: Team, on_dark: bool = False) -> str:
    code = ESPN_CODES[sport].get(team.abbreviation, team.abbreviation.lower())
    return URL.format(league=sport.value, variant="500-dark" if on_dark else "500", code=code)


Key = tuple[Sport, str, bool]  # sport, abbreviation, on_dark


class LogoStore:
    def __init__(self, cache_dir: Path, clock: Clock, client: httpx.AsyncClient | None = None) -> None:
        self._dir = cache_dir
        self._clock = clock
        self._client = client or httpx.AsyncClient(
            timeout=10, follow_redirects=True, headers={"User-Agent": USER_AGENT})
        self._images: dict[Key, Image.Image | None] = {}
        self._wanted: set[Key] = set()
        self._failed: dict[Key, datetime] = {}
        self.version = 0

    def _path(self, key: Key) -> Path:
        sport, abbreviation, on_dark = key
        # The size is part of the path so a size change never reuses old files.
        name = f"{abbreviation}{'-dark' if on_dark else ''}.png"
        return self._dir / str(CACHED_SIZE) / sport.value / name

    def get(self, sport: Sport, team: Team, on_dark: bool = False) -> Image.Image | None:
        if team.abbreviation == "TBD":
            return None
        key = (sport, team.abbreviation, on_dark)
        if key in self._images:
            return self._images[key]
        path = self._path(key)
        if path.exists():
            try:
                with Image.open(path) as image:
                    self._images[key] = image.convert("RGBA")
                return self._images[key]
            except OSError as exc:
                log.warning("ignoring unreadable logo %s: %s", path, exc)
        failed = self._failed.get(key)
        if failed is None or self._clock.now() - failed >= RETRY_AFTER:
            self._wanted.add(key)
        return None

    async def fetch_wanted(self) -> int:
        """Download queued logos; returns how many arrived."""
        loaded = 0
        for key in sorted(self._wanted):
            self._wanted.discard(key)
            sport, abbreviation, on_dark = key
            url = logo_url(sport, Team(id="-", abbreviation=abbreviation, name=abbreviation), on_dark)
            try:
                response = await self._client.get(url)
                response.raise_for_status()
                with Image.open(io.BytesIO(response.content)) as raw:
                    image = raw.convert("RGBA")
                image.thumbnail((CACHED_SIZE, CACHED_SIZE), Image.Resampling.LANCZOS)
            except (httpx.HTTPError, OSError) as exc:
                log.info("no logo for %s %s (%s); showing none", sport, abbreviation, exc)
                self._failed[key] = self._clock.now()
                continue
            path = self._path(key)
            path.parent.mkdir(parents=True, exist_ok=True)
            image.save(path)
            self._images[key] = image
            loaded += 1
        if loaded:
            self.version += 1
        return loaded

    async def close(self) -> None:
        await self._client.aclose()
