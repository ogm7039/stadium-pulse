"""Device configuration: strict, validated, loaded from YAML + environment."""

from __future__ import annotations

import os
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


# Every box is the same: hockey first, then football, then baseball, in every
# step of the game choice (see core/game_selection.py).
SPORT_PRIORITY = (Sport.NHL, Sport.NFL, Sport.MLB)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DeviceConfig(_Strict):
    name: str = Field(default="Stadium Pulse", min_length=1, max_length=60)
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


class LightingConfig(_Strict):
    # The one red score light. "simulator": drawn in the web UI. "spi": the LED on
    # the Pi's SPI data pin (GPIO10, pin 19) -- not written yet.
    backend: Literal["simulator", "spi"] = "simulator"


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
    final_hold_minutes: float = Field(default=180.0, ge=0, le=1440)


class SimulationConfig(_Strict):
    autoplay: bool = False
    autoplay_interval_seconds: float = Field(default=4.0, ge=0.5, le=600)


class WifiConfig(_Strict):
    # "networkmanager": the Pi (set by install_pi.sh). "simulator": pretend WiFi in the
    # web UI. "none": leave the WiFi alone (development without the simulator).
    backend: Literal["none", "simulator", "networkmanager"] = "none"
    interface: str = Field(default="wlan0", pattern=r"^[A-Za-z0-9_-]{1,15}$")
    # The box's own network for setting up WiFi, started when it has been offline this long.
    setup_ssid: str = Field(default="Stadium Pulse Setup", min_length=1, max_length=32)
    setup_password: str | None = Field(default=None, min_length=8, max_length=63)  # None = open
    offline_grace_seconds: float = Field(default=120.0, ge=10, le=3600)
    # While the setup network is up, try the saved networks again this often.
    retry_minutes: float = Field(default=5.0, ge=1, le=120)
    # Phones open the setup page when plain web requests (port 80) reach it.
    portal_port: int | None = Field(default=80, ge=1, le=65535)


class WebConfig(_Strict):
    host: str = "0.0.0.0"
    port: int = Field(default=8080, ge=1, le=65535)


class AppConfig(_Strict):
    device: DeviceConfig = Field(default_factory=DeviceConfig)
    sports: list[SportConfig] = Field(min_length=1)
    display: DisplayConfig = Field(default_factory=DisplayConfig)
    lighting: LightingConfig = Field(default_factory=LightingConfig)
    polling: PollingConfig = Field(default_factory=PollingConfig)
    selection: SelectionConfig = Field(default_factory=SelectionConfig)
    simulation: SimulationConfig = Field(default_factory=SimulationConfig)
    web: WebConfig = Field(default_factory=WebConfig)
    wifi: WifiConfig = Field(default_factory=WifiConfig)
    state_dir: Path = Path("var")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # Never read from YAML: secrets come from the environment only.
    admin_token: str | None = Field(default=None, exclude=True)

    @model_validator(mode="after")
    def _check_sports(self) -> AppConfig:
        sports = [s.sport for s in self.sports]
        if len(set(sports)) != len(sports):
            raise ValueError("each sport may appear only once in 'sports'")
        return self

    @property
    def sport_order(self) -> list[Sport]:
        """The enabled sports, hockey first, then football, then baseball."""
        enabled = {s.sport for s in self.sports}
        return [sport for sport in SPORT_PRIORITY if sport in enabled]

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
