from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# Field coordinate system (see docs/football-field.md):
#   ball_yards_from_home_goal is measured from the HOME team's goal line.
#   0   = home goal line, 50 = midfield, 100 = away goal line.
# Home always attacks toward 100, away toward 0. Providers that report
# "KC 35" style positions are converted into this absolute coordinate.


class FootballDetails(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["nfl"] = "nfl"
    quarter: int | None = Field(default=None, ge=1)  # 5+ = overtime
    clock: str | None = None
    # "home" / "away"; str (not Side) to avoid a circular import. Validated.
    possession: Literal["home", "away"] | None = None
    down: int | None = Field(default=None, ge=1, le=4)
    yards_to_go: int | None = Field(default=None, ge=0, le=100)
    goal_to_go: bool | None = None
    ball_yards_from_home_goal: float | None = Field(default=None, ge=0, le=100)
    red_zone: bool | None = None
    in_halftime: bool | None = None
    last_play: str | None = None
