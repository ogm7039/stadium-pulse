"""Sport-agnostic game models.

Convention used throughout the project: ``None`` means *unknown / not supplied
by the provider*. Code must never replace ``None`` with a plausible-looking
default such as ``0`` or "bases empty".
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from stadium_pulse.models.baseball import BaseballDetails
from stadium_pulse.models.football import FootballDetails
from stadium_pulse.models.hockey import HockeyDetails


class Sport(StrEnum):
    NHL = "nhl"
    NFL = "nfl"
    MLB = "mlb"


class Side(StrEnum):
    HOME = "home"
    AWAY = "away"

    @property
    def other(self) -> Side:
        return Side.AWAY if self is Side.HOME else Side.HOME


class GameStatus(StrEnum):
    SCHEDULED = "scheduled"
    PREGAME = "pregame"
    IN_PROGRESS = "in_progress"
    # Intermission / halftime / between innings: game started, clock not running.
    BREAK = "break"
    DELAYED = "delayed"
    FINAL = "final"
    POSTPONED = "postponed"
    CANCELLED = "cancelled"
    UNKNOWN = "unknown"

    @property
    def is_live(self) -> bool:
        return self in (GameStatus.IN_PROGRESS, GameStatus.BREAK, GameStatus.DELAYED)

    @property
    def is_upcoming(self) -> bool:
        return self in (GameStatus.SCHEDULED, GameStatus.PREGAME)


class DataSource(StrEnum):
    LIVE = "live"
    SIMULATED = "simulated"


class ScoreKind(StrEnum):
    GOAL = "goal"
    TOUCHDOWN = "touchdown"
    FIELD_GOAL = "field_goal"
    EXTRA_POINT = "extra_point"
    TWO_POINT = "two_point"
    SAFETY = "safety"
    RUN = "run"
    HOME_RUN = "home_run"
    OTHER = "other"


class Team(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    abbreviation: str = Field(min_length=1, max_length=4)
    name: str
    # "#RRGGBB" colours for the matrix; None when the provider has none.
    primary_color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    secondary_color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")


class ScoringPlay(BaseModel):
    """A scoring play the provider explicitly reported (i.e. confirmed)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    side: Side
    kind: ScoreKind
    points: int = Field(ge=0)
    period: int | None = None
    description: str | None = None


SportDetails = Annotated[
    HockeyDetails | FootballDetails | BaseballDetails,
    Field(discriminator="kind"),
]


class Game(BaseModel):
    """A normalized snapshot of one game at one moment."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    sport: Sport
    home: Team
    away: Team
    home_score: int | None = Field(default=None, ge=0)
    away_score: int | None = Field(default=None, ge=0)
    status: GameStatus
    status_detail: str | None = None
    scheduled_start: datetime
    source: DataSource
    # When the provider produced / we fetched this snapshot.
    fetched_at: datetime
    # None = provider does not report individual scoring plays at all, so
    # scoring can only be inferred from score differences.
    scoring_plays: tuple[ScoringPlay, ...] | None = None
    details: SportDetails | None = None

    def team(self, side: Side) -> Team:
        return self.home if side is Side.HOME else self.away

    def score(self, side: Side) -> int | None:
        return self.home_score if side is Side.HOME else self.away_score

    def side_of(self, team_abbreviation: str) -> Side | None:
        abbr = team_abbreviation.upper()
        if self.home.abbreviation.upper() == abbr:
            return Side.HOME
        if self.away.abbreviation.upper() == abbr:
            return Side.AWAY
        return None


class Freshness(StrEnum):
    FRESH = "fresh"
    STALE = "stale"  # we have data, but the last successful update is too old
    UNAVAILABLE = "unavailable"  # no successful update for this game yet
    NO_GAME = "no_game"  # nothing is selected


class GameRef(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    sport: Sport
    game_id: str


class DataHealth(BaseModel):
    """Data-freshness information shown to the user."""

    freshness: Freshness
    source: DataSource | None = None
    last_success: datetime | None = None
    last_error: str | None = None
    consecutive_failures: int = 0


SelectionMode = Literal["auto", "manual"]
