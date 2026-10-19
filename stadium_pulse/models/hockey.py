from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class HockeyDetails(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["nhl"] = "nhl"
    # 1-3 regulation, 4 = OT, 5 = shootout (regular season). None = unknown.
    period: int | None = Field(default=None, ge=1)
    period_label: str | None = None  # provider's label e.g. "OT", "2OT", "SO"
    clock: str | None = None  # "MM:SS" remaining in period
    clock_running: bool | None = None
    in_intermission: bool | None = None
    # Strength situation, only when the provider reports it reliably.
    home_skaters: int | None = Field(default=None, ge=0, le=6)
    away_skaters: int | None = Field(default=None, ge=0, le=6)
    home_empty_net: bool | None = None
    away_empty_net: bool | None = None
    # Shots on goal so far.
    home_shots: int | None = Field(default=None, ge=0)
    away_shots: int | None = Field(default=None, ge=0)
