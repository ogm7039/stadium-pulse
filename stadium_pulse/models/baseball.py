from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Bases(BaseModel):
    """Runner occupancy. Each value may individually be unknown (None)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    first: bool | None = None
    second: bool | None = None
    third: bool | None = None

    @property
    def fully_known(self) -> bool:
        return None not in (self.first, self.second, self.third)


class BaseballDetails(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["mlb"] = "mlb"
    inning: int | None = Field(default=None, ge=1)
    half: Literal["top", "bottom"] | None = None
    # True between half-innings ("Middle 5th", "End 7th").
    between_halves: bool | None = None
    balls: int | None = Field(default=None, ge=0, le=4)
    strikes: int | None = Field(default=None, ge=0, le=3)
    outs: int | None = Field(default=None, ge=0, le=3)
    # None = the provider did not supply base state at all.
    bases: Bases | None = None
    batter: str | None = None
    pitcher: str | None = None
    last_play: str | None = None
