"""User-editable settings (via the web UI), layered over the config file."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from stadium_pulse.config import AppConfig
from stadium_pulse.core.persistence import JsonStore
from stadium_pulse.models import Sport


class DeviceSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    favorite_teams: dict[Sport, list[str]]
    brightness: int = Field(ge=5, le=100)
    football_orientation: Literal["possession", "fixed"]
    goal_light_seconds: float = Field(gt=0, le=120)

    @model_validator(mode="before")
    @classmethod
    def _drop_retired(cls, data: object) -> object:
        # The screen no longer celebrates; older settings files still carry this.
        if isinstance(data, dict):
            data = {k: v for k, v in data.items() if k != "celebration_seconds"}
        return data

    @field_validator("favorite_teams")
    @classmethod
    def _clean(cls, value: dict[Sport, list[str]]) -> dict[Sport, list[str]]:
        cleaned: dict[Sport, list[str]] = {}
        for sport, teams in value.items():
            out = []
            for team in teams:
                t = team.strip().upper()
                if not (1 <= len(t) <= 4 and t.isalnum()):
                    raise ValueError(f"invalid team abbreviation {team!r}")
                if t not in out:
                    out.append(t)
            if len(out) > 10:
                raise ValueError("at most 10 favorite teams per sport")
            cleaned[sport] = out
        return cleaned


def defaults_from(config: AppConfig) -> DeviceSettings:
    return DeviceSettings(
        favorite_teams={s.sport: list(s.favorite_teams) for s in config.sports},
        brightness=config.display.brightness,
        football_orientation=config.lighting.football.orientation,
        goal_light_seconds=config.lighting.hockey.goal_light_seconds,
    )


class SettingsService:
    def __init__(self, config: AppConfig, path: Path) -> None:
        self._defaults = defaults_from(config)
        self._enabled = {s.sport for s in config.sports}
        self._store = JsonStore(path, DeviceSettings)
        loaded = self._store.load(self._defaults)
        # Drop sports that are no longer enabled in the config file.
        self.current = loaded.model_copy(update={"favorite_teams": {
            s: loaded.favorite_teams.get(s, self._defaults.favorite_teams.get(s, []))
            for s in self._enabled}})

    def update(self, changes: dict[str, object]) -> DeviceSettings:
        merged = DeviceSettings.model_validate({**self.current.model_dump(), **changes})
        unknown = set(merged.favorite_teams) - self._enabled
        if unknown:
            raise ValueError(f"sports not enabled on this device: {sorted(unknown)}")
        self.current = merged
        self._store.save(merged)
        return merged

    def reset(self) -> DeviceSettings:
        self.current = self._defaults
        self._store.save(self._defaults)
        return self._defaults
