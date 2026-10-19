from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from stadium_pulse.core.clock import ManualClock

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = REPO_ROOT / "config"


@pytest.fixture
def clock() -> ManualClock:
    return ManualClock(datetime(2026, 10, 19, 23, 0, tzinfo=UTC))
