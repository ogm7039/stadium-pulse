from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from stadium_pulse.config import ConfigError, Edition, load_config
from stadium_pulse.models import Sport
from tests.conftest import CONFIG_DIR


@pytest.mark.parametrize("name", ["hockey", "football", "baseball"])
def test_example_configs_load(name: str) -> None:
    config = load_config(CONFIG_DIR / f"{name}.example.yaml", env={})
    assert config.device.edition == Edition(name)
    assert config.sport_order[0] == config.device.edition.sport


def _write(tmp_path: Path, data: dict) -> Path:
    path = tmp_path / "device.yaml"
    path.write_text(yaml.safe_dump(data))
    return path


MINIMAL = {"device": {"edition": "hockey"}, "sports": [{"sport": "nhl"}]}


def test_minimal_config_defaults(tmp_path: Path) -> None:
    config = load_config(_write(tmp_path, MINIMAL), env={})
    assert config.primary_sport is Sport.NHL
    assert config.admin_token is None
    assert config.lighting.football.field_leds == 100


def test_primary_sport_first_even_if_listed_later(tmp_path: Path) -> None:
    data = {"device": {"edition": "baseball"}, "sports": [{"sport": "nhl"}, {"sport": "mlb"}]}
    config = load_config(_write(tmp_path, data), env={})
    assert config.sport_order == [Sport.MLB, Sport.NHL]


@pytest.mark.parametrize(
    "data, message",
    [
        ({"device": {"edition": "hockey"}, "sports": [{"sport": "nfl"}]}, "requires sport"),
        ({"device": {"edition": "curling"}, "sports": [{"sport": "nhl"}]}, "edition"),
        ({**MINIMAL, "sports": [{"sport": "nhl"}, {"sport": "nhl"}]}, "only once"),
        ({**MINIMAL, "surprise": 1}, "surprise"),
        ({**MINIMAL, "display": {"brightness": 500}}, "brightness"),
        ({**MINIMAL, "device": {"edition": "hockey", "timezone": "Mars/Base"}}, "timezone"),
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
