"""Device configuration: strict, validated, loaded from YAML + environment."""

from __future__ import annotations

import os
from enum import StrEnum
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from stadium_pulse.models import Sport

ENV_CONFIG = "STADIUM_PULSE_CONFIG"
ENV_ADMIN_TOKEN = "STADIUM_PULSE_ADMIN_TOKEN"
ENV_STATE_DIR = "STADIUM_PULSE_STATE_DIR"
ENV_LOG_LEVEL = "STADIUM_PULSE_LOG_LEVEL"


class Edition(StrEnum):
    """Which physical scoreboard this device is (decides its lighting hardware)."""

    HOCKEY = "hockey"
    FOOTBALL = "football"
    BASEBALL = "baseball"

    @property
    def sport(self) -> Sport:
        return {
            Edition.HOCKEY: Sport.NHL,
            Edition.FOOTBALL: Sport.NFL,
            Edition.BASEBALL: Sport.MLB,
        }[self]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DeviceConfig(_Strict):
    name: str = Field(default="Stadium Pulse", min_length=1, max_length=60)
    edition: Edition
    # IANA zone name for start times; None = system local time.
    timezone: str | None = None

    @field_validator("timezone")
    @classmethod
    def _valid_tz(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                ZoneInfo(value)
            except (ZoneInfoNotFoundError, ValueError) as exc:
                raise ValueError(f"unknown timezone {value!r}") from exc
        return value


class SportConfig(_Strict):
    sport: Sport
    provider: Literal["mock", "live"] = "mock"
    favorite_teams: list[str] = Field(default_factory=list)

    @field_validator("favorite_teams")
    @classmethod
    def _upper(cls, teams: list[str]) -> list[str]:
        cleaned = [t.strip().upper() for t in teams]
        for team in cleaned:
            if not (1 <= len(team) <= 4 and team.isalnum()):
                raise ValueError(f"invalid team abbreviation {team!r}")
        return cleaned


class DisplayConfig(_Strict):
    # "hdmi": the 720x720 LCD via pygame (full screen on the Pi, a window on a desktop).
    backend: Literal["simulator", "hdmi"] = "simulator"
    # Degrees to turn frames for the panel; "auto" = 90 if the screen reports portrait (0 for square).
    rotation: Literal["auto", 0, 90, 180, 270] = "auto"
    brightness: int = Field(default=100, ge=5, le=100)
    # Team logos from ESPN's logo CDN, cached under state_dir/logos.
    logos: bool = True
    # How often to check whether the picture changed (it is redrawn only then).
    fps: int = Field(default=10, ge=1, le=30)


class HockeyLightingConfig(_Strict):
    goal_light_seconds: float = Field(default=12.0, gt=0, le=120)


class FootballLightingConfig(_Strict):
    field_leds: int = Field(default=100, ge=10, le=300)
    endzone_leds: int = Field(default=1, ge=0, le=20)
    # "possession": offense always attacks left -> right.
    # "fixed": home team defends the left end zone all game.
    orientation: Literal["possession", "fixed"] = "possession"
    show_first_down_marker: bool = True
    celebration_seconds: float = Field(default=8.0, gt=0, le=60)


class BaseballLightingConfig(_Strict):
    home_run_strip_leds: int = Field(default=30, ge=0, le=300)
    celebration_seconds: float = Field(default=8.0, gt=0, le=60)


class LightingConfig(_Strict):
    backend: Literal["simulator", "gpio", "serial"] = "simulator"
    # How long to keep showing the last known value when a field goes missing.
    hold_unknown_seconds: float = Field(default=30.0, ge=0, le=600)
    hockey: HockeyLightingConfig = Field(default_factory=HockeyLightingConfig)
    football: FootballLightingConfig = Field(default_factory=FootballLightingConfig)
    baseball: BaseballLightingConfig = Field(default_factory=BaseballLightingConfig)


class PollingConfig(_Strict):
    live_interval_seconds: float = Field(default=10.0, ge=1, le=300)
    idle_interval_seconds: float = Field(default=60.0, ge=5, le=3600)
    schedule_refresh_seconds: float = Field(default=300.0, ge=10, le=86400)
    request_timeout_seconds: float = Field(default=8.0, gt=0, le=60)
    max_retries: int = Field(default=2, ge=0, le=5)
    max_backoff_seconds: float = Field(default=120.0, ge=1, le=3600)
    stale_after_seconds: float = Field(default=60.0, ge=5, le=3600)

    @model_validator(mode="after")
    def _stale_vs_interval(self) -> PollingConfig:
        if self.stale_after_seconds <= self.live_interval_seconds:
            raise ValueError("stale_after_seconds must exceed live_interval_seconds")
        return self


class SelectionConfig(_Strict):
    # Keep a favorite's final score up for this long when nothing is live.
    final_hold_minutes: float = Field(default=90.0, ge=0, le=1440)


class SimulationConfig(_Strict):
    autoplay: bool = False
    autoplay_interval_seconds: float = Field(default=4.0, ge=0.5, le=600)


class WebConfig(_Strict):
    host: str = "0.0.0.0"
    port: int = Field(default=8080, ge=1, le=65535)


class AppConfig(_Strict):
    device: DeviceConfig
    sports: list[SportConfig] = Field(min_length=1)
    display: DisplayConfig = Field(default_factory=DisplayConfig)
    lighting: LightingConfig = Field(default_factory=LightingConfig)
    polling: PollingConfig = Field(default_factory=PollingConfig)
    selection: SelectionConfig = Field(default_factory=SelectionConfig)
    simulation: SimulationConfig = Field(default_factory=SimulationConfig)
    web: WebConfig = Field(default_factory=WebConfig)
    state_dir: Path = Path("var")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # Never read from YAML: secrets come from the environment only.
    admin_token: str | None = Field(default=None, exclude=True)

    @model_validator(mode="after")
    def _check_sports(self) -> AppConfig:
        sports = [s.sport for s in self.sports]
        if len(set(sports)) != len(sports):
            raise ValueError("each sport may appear only once in 'sports'")
        if self.device.edition.sport not in sports:
            raise ValueError(
                f"edition {self.device.edition} requires sport "
                f"{self.device.edition.sport} in 'sports'"
            )
        return self

    @property
    def primary_sport(self) -> Sport:
        return self.device.edition.sport

    @property
    def sport_order(self) -> list[Sport]:
        """Primary sport first, then fallback sports in configured order."""
        rest = [s.sport for s in self.sports if s.sport != self.primary_sport]
        return [self.primary_sport, *rest]

    def sport_config(self, sport: Sport) -> SportConfig | None:
        return next((s for s in self.sports if s.sport == sport), None)


class ConfigError(Exception):
    pass


def load_config(path: Path | str | None = None, env: dict[str, str] | None = None) -> AppConfig:
    env = dict(os.environ) if env is None else env
    raw_path = path or env.get(ENV_CONFIG)
    if not raw_path:
        raise ConfigError(f"no config file given (use --config or set {ENV_CONFIG})")
    config_path = Path(raw_path)
    try:
        data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"config file not found: {config_path}") from exc
    except yaml.YAMLError as exc:
        raise ConfigError(f"invalid YAML in {config_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{config_path} must contain a mapping at the top level")
    if "admin_token" in data:
        raise ConfigError(f"admin_token must be set via {ENV_ADMIN_TOKEN}, not the config file")

    if env.get(ENV_STATE_DIR):
        data["state_dir"] = env[ENV_STATE_DIR]
    if env.get(ENV_LOG_LEVEL):
        data["log_level"] = env[ENV_LOG_LEVEL].upper()
    token = env.get(ENV_ADMIN_TOKEN) or None
    data["admin_token"] = token

    try:
        return AppConfig.model_validate(data)
    except ValueError as exc:
        raise ConfigError(f"invalid configuration in {config_path}:\n{exc}") from exc
