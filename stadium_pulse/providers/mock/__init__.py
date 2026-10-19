from __future__ import annotations

from stadium_pulse.core.clock import Clock
from stadium_pulse.models import Sport
from stadium_pulse.providers.mock import scenarios_mlb, scenarios_nfl, scenarios_nhl
from stadium_pulse.providers.mock.provider import MockProvider, ScenarioFactory, SimStep

DEFAULT_SCENARIOS: dict[Sport, list[ScenarioFactory]] = {
    Sport.NHL: scenarios_nhl.SCENARIOS,
    Sport.NFL: scenarios_nfl.SCENARIOS,
    Sport.MLB: scenarios_mlb.SCENARIOS,
}


def default_mock_provider(sport: Sport, clock: Clock) -> MockProvider:
    return MockProvider(sport, DEFAULT_SCENARIOS[sport], clock)


__all__ = ["DEFAULT_SCENARIOS", "MockProvider", "SimStep", "default_mock_provider"]
