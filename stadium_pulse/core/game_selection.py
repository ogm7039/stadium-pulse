"""Which game should the scoreboard show?"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, model_validator

from stadium_pulse.models import Game, GameRef, GameStatus, Sport
from stadium_pulse.models.common import SelectionMode


class Selection(BaseModel):
    """Persisted user choice."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    mode: SelectionMode = "auto"
    game: GameRef | None = None

    @model_validator(mode="after")
    def _manual_needs_game(self) -> Selection:
        if self.mode == "manual" and self.game is None:
            raise ValueError("manual selection requires a game")
        return self


class Reason(StrEnum):
    MANUAL = "manual"
    FAVORITE_LIVE = "favorite_live"
    LIVE = "live"
    FAVORITE_RECENT_FINAL = "favorite_recent_final"
    FAVORITE_UPCOMING = "favorite_upcoming"
    UPCOMING = "upcoming"


class Choice(BaseModel):
    model_config = ConfigDict(frozen=True)

    ref: GameRef
    reason: Reason


def _ref(game: Game) -> GameRef:
    return GameRef(sport=game.sport, game_id=game.id)


def _is_favorite(game: Game, favorites: Mapping[Sport, Sequence[str]]) -> bool:
    teams = {t.upper() for t in favorites.get(game.sport, ())}
    return game.home.abbreviation.upper() in teams or game.away.abbreviation.upper() in teams


def choose_auto(
    catalog: Mapping[Sport, Sequence[Game]],
    sport_order: Sequence[Sport],
    favorites: Mapping[Sport, Sequence[str]],
    now: datetime,
    final_hold: timedelta,
    current: GameRef | None = None,
) -> Choice | None:
    """Pick a game by priority tier; stay on ``current`` if it is in the best tier.

    1. a live game with a favorite team (sports in priority order)
    2. any live game (primary sport first)
    3. a favorite's game that finished within ``final_hold``
    4. the next upcoming favorite game
    5. the next upcoming game of any team
    """
    ordered = [g for sport in sport_order for g in catalog.get(sport, ())]
    fav = [g for g in ordered if _is_favorite(g, favorites)]

    tiers: list[tuple[Reason, list[Game]]] = [
        (Reason.FAVORITE_LIVE, [g for g in fav if g.status.is_live]),
        (Reason.LIVE, [g for g in ordered if g.status.is_live]),
        (
            Reason.FAVORITE_RECENT_FINAL,
            # The provider gives no end time, so approximate it from the start.
            [g for g in fav if g.status is GameStatus.FINAL
             and now - g.scheduled_start <= final_hold + timedelta(hours=3)],
        ),
        (Reason.FAVORITE_UPCOMING, sorted((g for g in fav if g.status.is_upcoming),
                                          key=lambda g: g.scheduled_start)),
        (Reason.UPCOMING, sorted((g for g in ordered if g.status.is_upcoming),
                                 key=lambda g: g.scheduled_start)),
    ]
    for reason, games in tiers:
        if not games:
            continue
        refs = [_ref(g) for g in games]
        if current in refs:
            return Choice(ref=current, reason=reason)
        return Choice(ref=refs[0], reason=reason)
    return None
