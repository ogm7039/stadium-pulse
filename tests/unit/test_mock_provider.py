from __future__ import annotations

import pytest

from stadium_pulse.core.clock import ManualClock
from stadium_pulse.models import GameStatus, Sport
from stadium_pulse.providers.base import GameNotFoundError, GameProvider, ProviderUnavailableError
from stadium_pulse.providers.mock import DEFAULT_SCENARIOS, default_mock_provider


@pytest.mark.parametrize("sport", list(Sport))
def test_scenarios_are_valid_and_deterministic(sport: Sport, clock: ManualClock) -> None:
    for factory in DEFAULT_SCENARIOS[sport]:
        first = factory(clock.now())
        second = factory(clock.now())
        assert first == second
        assert all(frame.sport is sport for frame in first)
        # Scores never go backwards in our scripted games.
        for prev, curr in zip(first, first[1:]):
            for attr in ("home_score", "away_score"):
                a, b = getattr(prev, attr), getattr(curr, attr)
                if a is not None and b is not None:
                    assert b >= a


@pytest.mark.parametrize("sport", list(Sport))
async def test_each_sport_has_live_upcoming_and_final(sport: Sport, clock: ManualClock) -> None:
    provider = default_mock_provider(sport, clock)
    assert isinstance(provider, GameProvider)
    statuses = {g.status for g in await provider.list_games()}
    assert GameStatus.SCHEDULED in statuses
    assert GameStatus.FINAL in statuses
    assert any(s.is_live for s in statuses)


async def test_advance_reset_and_bounds(clock: ManualClock) -> None:
    provider = default_mock_provider(Sport.NHL, clock)
    gid = "nhl-bos-tor"
    assert (await provider.get_game(gid)).status is GameStatus.PREGAME
    step = provider.advance(gid)
    assert step.step == 1
    assert (await provider.get_game(gid)).status is GameStatus.IN_PROGRESS
    for _ in range(100):
        provider.advance(gid)
    final = await provider.get_game(gid)
    assert final.status is GameStatus.FINAL
    assert (final.away_score, final.home_score) == (3, 1)
    provider.reset(gid)
    assert (await provider.get_game(gid)).status is GameStatus.PREGAME


async def test_fetched_at_uses_clock(clock: ManualClock) -> None:
    provider = default_mock_provider(Sport.MLB, clock)
    clock.advance(30)
    game = await provider.get_game("mlb-nyy-bos")
    assert game.fetched_at == clock.now()


async def test_outage_and_unknown_game(clock: ManualClock) -> None:
    provider = default_mock_provider(Sport.NFL, clock)
    provider.set_outage(True)
    with pytest.raises(ProviderUnavailableError):
        await provider.list_games()
    provider.set_outage(False)
    with pytest.raises(GameNotFoundError):
        await provider.get_game("nope")


async def test_autoplay_skips_finished_and_static_games(clock: ManualClock) -> None:
    provider = default_mock_provider(Sport.MLB, clock)
    stepped = {s.game_id for s in provider.advance_live_games()}
    assert stepped == {"mlb-nyy-bos", "mlb-lad-sf"}
