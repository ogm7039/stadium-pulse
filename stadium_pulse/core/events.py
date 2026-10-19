"""Typed event contract. Every event published on the bus is one of these."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from stadium_pulse.models import Bases, Side, Sport


class _Event(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    game_id: str
    sport: Sport
    at: datetime


class _Scoring(_Event):
    side: Side
    # True when backed by a provider scoring play; False when inferred from a
    # score difference alone.
    confirmed: bool
    play_id: str | None = None


# -- generic ------------------------------------------------------------------
class GameStarted(_Event):
    type: Literal["game_started"] = "game_started"


class BreakStarted(_Event):
    """Intermission / halftime / between half-innings."""

    type: Literal["break_started"] = "break_started"
    label: str | None = None


class GameFinal(_Event):
    type: Literal["game_final"] = "game_final"
    home_score: int | None
    away_score: int | None


class ScoreChanged(_Event):
    type: Literal["score_changed"] = "score_changed"
    home_score: int
    away_score: int
    previous_home: int
    previous_away: int

    @property
    def correction(self) -> bool:
        return self.home_score < self.previous_home or self.away_score < self.previous_away


class PeriodChanged(_Event):
    """Hockey period or football quarter."""

    type: Literal["period_changed"] = "period_changed"
    period: int
    previous: int


# -- hockey -------------------------------------------------------------------
class GoalScored(_Scoring):
    type: Literal["goal_scored"] = "goal_scored"
    goals: int = 1


# -- football -----------------------------------------------------------------
class TouchdownScored(_Scoring):
    type: Literal["touchdown_scored"] = "touchdown_scored"


class FieldGoalScored(_Scoring):
    type: Literal["field_goal_scored"] = "field_goal_scored"


class PossessionChanged(_Event):
    type: Literal["possession_changed"] = "possession_changed"
    possession: Side
    previous: Side


class FieldPositionChanged(_Event):
    type: Literal["field_position_changed"] = "field_position_changed"
    yards_from_home_goal: float
    previous: float


# -- baseball -----------------------------------------------------------------
class RunsScored(_Scoring):
    type: Literal["runs_scored"] = "runs_scored"
    runs: int
    # None when inferred: we cannot tell how the runs scored.
    home_run: bool | None


class InningChanged(_Event):
    type: Literal["inning_changed"] = "inning_changed"
    inning: int
    half: Literal["top", "bottom"]


class BaseOccupancyChanged(_Event):
    type: Literal["base_occupancy_changed"] = "base_occupancy_changed"
    bases: Bases
    previous: Bases


Event = Annotated[
    GameStarted
    | BreakStarted
    | GameFinal
    | ScoreChanged
    | PeriodChanged
    | GoalScored
    | TouchdownScored
    | FieldGoalScored
    | PossessionChanged
    | FieldPositionChanged
    | RunsScored
    | InningChanged
    | BaseOccupancyChanged,
    Field(discriminator="type"),
]

ScoringEvent = GoalScored | TouchdownScored | FieldGoalScored | RunsScored
