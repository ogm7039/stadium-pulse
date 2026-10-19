"""Shared test builders."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from typing import Any

from stadium_pulse.core.events import Event
from stadium_pulse.models import DataSource, Game, GameStatus, Sport, Team

T0 = datetime(2026, 10, 19, 23, 0, tzinfo=UTC)

TEAMS = {
    "BOS": Team(id="bos", abbreviation="BOS", name="Boston", primary_color="#FFB81C"),
    "TOR": Team(id="tor", abbreviation="TOR", name="Toronto", primary_color="#00205B"),
    "NYR": Team(id="nyr", abbreviation="NYR", name="New York"),
    "MTL": Team(id="mtl", abbreviation="MTL", name="Montreal"),
}


def make_game(
    game_id: str = "g1",
    sport: Sport = Sport.NHL,
    away: str = "BOS",
    home: str = "TOR",
    status: GameStatus = GameStatus.IN_PROGRESS,
    start: datetime = T0,
    fetched_offset: float = 0,
    **kw: Any,
) -> Game:
    details = kw.pop("details", {"kind": sport.value})
    return Game.model_validate({
        "id": game_id, "sport": sport, "home": TEAMS[home], "away": TEAMS[away],
        "status": status, "scheduled_start": start, "source": DataSource.SIMULATED,
        "fetched_at": T0 + timedelta(seconds=fetched_offset), "details": details, **kw,
    })


def types(events: Iterable[Event]) -> Counter[str]:
    return Counter(e.type for e in events)
