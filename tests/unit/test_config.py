from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from stadium_pulse.config import ConfigError, load_config
from stadium_pulse.models import Sport
from tests.conftest import CONFIG_DIR


def test_example_config_loads() -> None:
    config = load_config(CONFIG_DIR / "example.yaml", env={})
    assert config.sport_order == [Sport.NHL, Sport.NFL, Sport.MLB]
    assert config.lighting.backend == "simulator"


def _write(tmp_path: Path, data: dict) -> Path:
    path = tmp_path / "device.yaml"
    path.write_text(yaml.safe_dump(data))
    return path


MINIMAL = {"sports": [{"sport": "nhl"}]}


def test_minimal_config_defaults(tmp_path: Path) -> None:
    config = load_config(_write(tmp_path, MINIMAL), env={})
    assert config.sport_order == [Sport.NHL]
    assert config.device.name == "Stadium Pulse"
    assert config.admin_token is None
    assert config.lighting.backend == "simulator"
    assert config.selection.final_hold_minutes == 180


def test_sports_always_hockey_then_football_then_baseball(tmp_path: Path) -> None:
    data = {"sports": [{"sport": "mlb"}, {"sport": "nhl"}, {"sport": "nfl"}]}
    config = load_config(_write(tmp_path, data), env={})
    assert config.sport_order == [Sport.NHL, Sport.NFL, Sport.MLB]


def test_old_edition_configs_are_rejected(tmp_path: Path) -> None:
    # Editions are gone: an old per-sport config fails loudly instead of half-working.
    with pytest.raises(ConfigError, match="edition"):
        load_config(_write(tmp_path, {"device": {"edition": "hockey"}, **MINIMAL}), env={})
    with pytest.raises(ConfigError, match="hockey"):
        load_config(_write(tmp_path, {**MINIMAL, "lighting": {"hockey": {}}}), env={})


@pytest.mark.parametrize(
    "data, message",
    [
        ({"sports": [{"sport": "curling"}]}, "sport"),
        ({"sports": []}, "sports"),
        ({**MINIMAL, "sports": [{"sport": "nhl"}, {"sport": "nhl"}]}, "only once"),
        ({**MINIMAL, "surprise": 1}, "surprise"),
        ({**MINIMAL, "display": {"brightness": 500}}, "brightness"),
        ({**MINIMAL, "device": {"timezone": "Mars/Base"}}, "timezone"),
        ({**MINIMAL, "lighting": {"backend": "serial"}}, "backend"),
        ({**MINIMAL, "sports": [{"sport": "nhl", "favorite_teams": ["B O S"]}]}, "abbreviation"),
        ({**MINIMAL, "polling": {"live_interval_seconds": 30, "stale_after_seconds": 20}}, "stale"),
    ],
)
def test_invalid_configs_rejected(tmp_path: Path, data: dict, message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        load_config(_write(tmp_path, data), env={})


def test_secrets_only_from_environment(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="admin_token"):
        load_config(_write(tmp_path, {**MINIMAL, "admin_token": "x"}), env={})
    config = load_config(
        _write(tmp_path, MINIMAL),
        env={"STADIUM_PULSE_ADMIN_TOKEN": "s3cret", "STADIUM_PULSE_STATE_DIR": "/tmp/sp"},
    )
    assert config.admin_token == "s3cret"
    assert str(config.state_dir) == "/tmp/sp"
    assert "s3cret" not in config.model_dump_json()


def test_missing_file_and_bad_yaml(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.yaml", env={})
    bad = tmp_path / "bad.yaml"
    bad.write_text("device: [unclosed")
    with pytest.raises(ConfigError, match="invalid YAML"):
        load_config(bad, env={})
    with pytest.raises(ConfigError, match="no config"):
        load_config(None, env={})


def test_favorites_normalized(tmp_path: Path) -> None:
    data = {**MINIMAL, "sports": [{"sport": "nhl", "favorite_teams": ["bos", " tor "]}]}
    config = load_config(_write(tmp_path, data), env={})
    assert config.sports[0].favorite_teams == ["BOS", "TOR"]
