"""GameService with the mock provider, a manual clock and no real sleeping."""

from __future__ import annotations

from datetime import timedelta

import pytest

from stadium_pulse.config import PollingConfig
from stadium_pulse.core.clock import ManualClock
from stadium_pulse.core.event_bus import EventBus
from stadium_pulse.core.events import Event, GoalScored
from stadium_pulse.core.game_selection import Reason, Selection
from stadium_pulse.core.orchestrator import GameService
from stadium_pulse.models import Freshness, GameRef, GameStatus, Sport
from stadium_pulse.providers.base import ProviderUnavailableError
from stadium_pulse.providers.mock import MockProvider, default_mock_provider
from stadium_pulse.sports.registry import default_rules

POLLING = PollingConfig(live_interval_seconds=10, stale_after_seconds=60, max_retries=1)


async def _no_sleep(_: float) -> None:
    return None


def build(clock: ManualClock, favorites: dict | None = None, sports=(Sport.NHL, Sport.NFL)):  # noqa: ANN001,ANN201
    providers = {s: default_mock_provider(s, clock) for s in sports}
    bus = EventBus()
    events: list[Event] = []
    bus.subscribe(events.append)
    service = GameService(
        providers=providers, sport_order=list(sports), rules=default_rules(), bus=bus,
        clock=clock, polling=POLLING, selection=Selection(),
        favorites=lambda: favorites if favorites is not None else {Sport.NHL: ["BOS"]},
        sleep=_no_sleep,
    )
    return service, providers, events


async def test_auto_selects_favorite_and_celebrates_once(clock: ManualClock) -> None:
    service, providers, events = build(clock)
    nhl: MockProvider = providers[Sport.NHL]  # type: ignore[assignment]
    await service.cycle()
    # BOS game is still pregame, so the live NYR/MTL game wins for now.
    assert service.view().reason is Reason.LIVE
    nhl.advance("nhl-bos-tor")  # puck drop
    service.wake(refresh_catalog=True)
    await service.cycle()
    view = service.view()
    assert view.ref == GameRef(sport=Sport.NHL, game_id="nhl-bos-tor")
    assert view.reason is Reason.FAVORITE_LIVE
    assert view.health.freshness is Freshness.FRESH
    assert events == []  # first sight of the game is a baseline

    for _ in range(3):  # clock runs, then BOS scores
        nhl.advance("nhl-bos-tor")
        await service.cycle()
    await service.cycle()  # same state again
    goals = [e for e in events if isinstance(e, GoalScored)]
    assert len(goals) == 1 and goals[0].confirmed


async def test_manual_selection_overrides_auto(clock: ManualClock) -> None:
    service, _, _ = build(clock)
    ref = GameRef(sport=Sport.NFL, game_id="nfl-phi-dal")
    service.set_selection(Selection(mode="manual", game=ref))
    await service.cycle()
    view = service.view()
    assert view.ref == ref and view.reason is Reason.MANUAL
    assert view.game is not None and view.game.status is GameStatus.SCHEDULED


async def test_outage_goes_stale_then_recovers_without_false_celebration(clock: ManualClock) -> None:
    service, providers, events = build(clock, sports=(Sport.NHL,))
    nhl: MockProvider = providers[Sport.NHL]  # type: ignore[assignment]
    ref = GameRef(sport=Sport.NHL, game_id="nhl-bos-tor")
    service.set_selection(Selection(mode="manual", game=ref))
    nhl.advance(ref.game_id)
    await service.cycle()

    nhl.set_outage(True)
    clock.advance(30)
    await service.cycle()  # must not raise
    view = service.view()
    assert view.health.freshness is Freshness.FRESH
    assert view.health.consecutive_failures == 1
    assert "outage" in (view.health.last_error or "")
    clock.advance(60)
    assert service.view().health.freshness is Freshness.STALE
    assert service.view().game is not None  # last known state kept for display

    for _ in range(3):  # a goal happens while we're offline
        nhl.advance(ref.game_id)
    nhl.set_outage(False)
    await service.cycle()
    assert service.view().health.freshness is Freshness.FRESH
    assert not [e for e in events if isinstance(e, GoalScored)]


async def test_unavailable_before_first_success_and_backoff(clock: ManualClock) -> None:
    service, providers, _ = build(clock, sports=(Sport.NHL,))
    providers[Sport.NHL].set_outage(True)  # type: ignore[attr-defined]
    service.set_selection(Selection(mode="manual",
                                    game=GameRef(sport=Sport.NHL, game_id="nhl-bos-tor")))
    await service.cycle()
    view = service.view()
    assert view.health.freshness is Freshness.UNAVAILABLE
    assert view.game is None
    first = service._next_delay()
    await service.cycle()
    assert service._next_delay() > first
    assert service._next_delay() <= POLLING.max_backoff_seconds


async def test_unknown_manual_game_reports_error(clock: ManualClock) -> None:
    service, _, _ = build(clock)
    service.set_selection(Selection(mode="manual", game=GameRef(sport=Sport.NHL, game_id="nope")))
    await service.cycle()
    assert "no mock game" in (service.view().health.last_error or "")


async def test_no_games_at_all(clock: ManualClock) -> None:
    provider = MockProvider(Sport.NHL, [], clock)
    service = GameService({Sport.NHL: provider}, [Sport.NHL], default_rules(), EventBus(),
                          clock, POLLING, Selection(), favorites=dict)
    await service.cycle()
    assert service.view().health.freshness is Freshness.NO_GAME


async def test_timeouts_are_retried_then_reported(clock: ManualClock) -> None:
    from stadium_pulse.core.retry import call_with_retry

    calls = 0

    async def flaky() -> str:
        nonlocal calls
        calls += 1
        if calls < 2:
            raise ProviderUnavailableError("blip")
        return "ok"

    assert await call_with_retry(flaky, what="x", timeout=1, retries=2, sleep=_no_sleep) == "ok"

    async def hangs() -> None:
        import asyncio
        await asyncio.sleep(10)

    with pytest.raises(ProviderUnavailableError, match="timed out"):
        await call_with_retry(hangs, what="x", timeout=0.01, retries=1, sleep=_no_sleep)


async def test_listener_receives_views(clock: ManualClock) -> None:
    service, _, _ = build(clock)
    seen = []
    service.add_listener(seen.append)
    await service.cycle()
    assert seen and seen[-1].ref is not None
    assert timedelta(seconds=service._next_delay()) <= timedelta(seconds=60)
