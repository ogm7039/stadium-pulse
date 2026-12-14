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


# Favorite live games go football first: the NFL team plays once a week, so its
# game beats a favorite hockey or baseball game (owner, 2026-12-14). Generic live
# games keep the config's order (hockey, football, baseball).
FAVORITE_LIVE_ORDER = (Sport.NFL, Sport.NHL, Sport.MLB)


def _ref(game: Game) -> GameRef:
    return GameRef(sport=game.sport, game_id=game.id)


def is_favorite(game: Game, favorites: Mapping[Sport, Sequence[str]]) -> bool:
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
    """Pick the game to show, by the owner's priority list.

    1. a favorite team's live game: football, then hockey, then baseball
       (``FAVORITE_LIVE_ORDER``), each sport its own step
    2. any live game, sport by sport in ``sport_order`` (hockey, football, baseball)
    3. a favorite's game that finished within ``final_hold`` (latest first)
    4. the favorite team game that starts soonest, any sport
    5. the game that starts soonest, any team (ties go by ``sport_order``)

    A game in an earlier step always takes over. Within one step the screen
    stays on ``current`` while it still qualifies, so two live games of the
    same sport do not swap back and forth.
    """
    by_sport = {sport: list(catalog.get(sport, ())) for sport in sport_order}
    ordered = [g for sport in sport_order for g in by_sport[sport]]

    steps: list[tuple[Reason, list[Game]]] = []
    for sport in [s for s in FAVORITE_LIVE_ORDER if s in by_sport]:
        steps.append((Reason.FAVORITE_LIVE, [g for g in by_sport[sport]
                                             if g.status.is_live and is_favorite(g, favorites)]))
    for sport in sport_order:
        steps.append((Reason.LIVE, [g for g in by_sport[sport] if g.status.is_live]))
    fav = [g for g in ordered if is_favorite(g, favorites)]
    steps += [
        (
            Reason.FAVORITE_RECENT_FINAL,
            # The provider gives no end time, so approximate it from the start.
            sorted((g for g in fav if g.status is GameStatus.FINAL
                    and now - g.scheduled_start <= final_hold + timedelta(hours=3)),
                   key=lambda g: g.scheduled_start, reverse=True),
        ),
        (Reason.FAVORITE_UPCOMING, sorted((g for g in fav if g.status.is_upcoming),
                                          key=lambda g: g.scheduled_start)),
        (Reason.UPCOMING, sorted((g for g in ordered if g.status.is_upcoming),
                                 key=lambda g: g.scheduled_start)),
    ]
    for reason, games in steps:
        if not games:
            continue
        refs = [_ref(g) for g in games]
        if current in refs:
            return Choice(ref=current, reason=reason)
        return Choice(ref=refs[0], reason=reason)
    return None
