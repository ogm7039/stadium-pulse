"""The polling loop: decides what to show, fetches it, detects events."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from pydantic import BaseModel, ConfigDict

from stadium_pulse.config import PollingConfig
from stadium_pulse.core.clock import Clock
from stadium_pulse.core.event_bus import EventBus
from stadium_pulse.core.game_selection import Choice, Reason, Selection, choose_auto
from stadium_pulse.core.retry import Sleep, call_with_retry
from stadium_pulse.core.state_monitor import GameTracker
from stadium_pulse.models import DataHealth, DataSource, Freshness, Game, GameRef, Sport
from stadium_pulse.providers.base import GameProvider, ProviderError
from stadium_pulse.sports.base import SportRules

log = logging.getLogger(__name__)

FavoritesFn = Callable[[], Mapping[Sport, Sequence[str]]]
ViewListener = Callable[["GameView"], None]


class GameView(BaseModel):
    """Everything the outputs (display, lighting, UI) need about the current game."""

    model_config = ConfigDict(frozen=True)

    ref: GameRef | None
    reason: Reason | None
    game: Game | None
    health: DataHealth


@dataclass
class _Health:
    last_success: datetime | None = None
    last_error: str | None = None
    failures: int = 0

    def freshness(self, now: datetime, stale_after: timedelta) -> Freshness:
        if self.last_success is None:
            return Freshness.UNAVAILABLE
        if now - self.last_success > stale_after:
            return Freshness.STALE
        return Freshness.FRESH


@dataclass
class _SportCatalog:
    games: list[Game] = field(default_factory=list)
    health: _Health = field(default_factory=_Health)
    fetched_at: datetime | None = None


class GameService:
    def __init__(
        self,
        providers: Mapping[Sport, GameProvider],
        sport_order: Sequence[Sport],
        rules: Mapping[Sport, SportRules],
        bus: EventBus,
        clock: Clock,
        polling: PollingConfig,
        selection: Selection,
        favorites: FavoritesFn,
        final_hold: timedelta = timedelta(minutes=90),
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self._providers = dict(providers)
        self._order = [s for s in sport_order if s in self._providers]
        self._bus = bus
        self._clock = clock
        self._polling = polling
        self._favorites = favorites
        self._final_hold = final_hold
        self._sleep = sleep
        self._tracker = GameTracker(rules)
        self._selection = selection
        self._catalog: dict[Sport, _SportCatalog] = {s: _SportCatalog() for s in self._order}
        self._choice: Choice | None = None
        self._game: Game | None = None
        self._health = _Health()
        self._listeners: list[ViewListener] = []
        self._wake = asyncio.Event()
        self._catalog_dirty = True

    # -- public API -------------------------------------------------------
    @property
    def selection(self) -> Selection:
        return self._selection

    def set_selection(self, selection: Selection) -> None:
        self._selection = selection
        self.wake()

    def add_listener(self, listener: ViewListener) -> None:
        self._listeners.append(listener)

    def wake(self, refresh_catalog: bool = False) -> None:
        """Run a cycle now (selection changed, simulation stepped, ...)."""
        self._catalog_dirty = self._catalog_dirty or refresh_catalog
        self._wake.set()

    def catalog(self) -> dict[Sport, list[Game]]:
        return {s: list(c.games) for s, c in self._catalog.items()}

    def catalog_health(self) -> dict[Sport, DataHealth]:
        now = self._clock.now()
        return {s: self._data_health(c.health, now, self._providers[s].source)
                for s, c in self._catalog.items()}

    def view(self) -> GameView:
        now = self._clock.now()
        if self._choice is None:
            return GameView(ref=None, reason=None, game=None,
                            health=DataHealth(freshness=Freshness.NO_GAME))
        source = self._providers[self._choice.ref.sport].source
        return GameView(
            ref=self._choice.ref,
            reason=self._choice.reason,
            game=self._game,
            health=self._data_health(self._health, now, source),
        )

    async def run(self) -> None:
        log.info("game service started (sports: %s)", ", ".join(self._order))
        while True:
            try:
                await self.cycle()
            except asyncio.CancelledError:
                raise
            except Exception:  # never let one bad cycle kill the loop
                log.exception("unexpected error in game service cycle")
            delay = self._next_delay()
            self._wake.clear()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), delay)

    async def cycle(self) -> None:
        now = self._clock.now()
        if self._catalog_due(now):
            await self._refresh_catalogs()

        choice = self._resolve()
        if choice is None or self._choice is None or choice.ref != self._choice.ref:
            self._switch(choice)
        else:
            self._choice = choice  # same game, possibly a new reason
        if self._choice is not None:
            await self._poll_current()
        self._notify()

    # -- internals --------------------------------------------------------
    def _resolve(self) -> Choice | None:
        sel = self._selection
        if sel.mode == "manual" and sel.game is not None:
            if sel.game.sport in self._providers:
                return Choice(ref=sel.game, reason=Reason.MANUAL)
            log.warning("manual selection %s is for a disabled sport; using auto", sel.game)
        current = self._choice.ref if self._choice else None
        return choose_auto(
            self.catalog(), self._order, self._favorites(), self._clock.now(),
            self._final_hold, current=current,
        )

    def _switch(self, choice: Choice | None) -> None:
        log.info("now showing %s (%s)", choice.ref if choice else "nothing",
                 choice.reason if choice else "-")
        self._choice = choice
        self._tracker.reset()
        self._health = _Health()
        # Show the catalog's copy immediately, but it does not count as a
        # successful fetch of the game itself.
        self._game = self._find_in_catalog(choice.ref) if choice else None

    async def _poll_current(self) -> None:
        assert self._choice is not None
        ref = self._choice.ref
        provider = self._providers[ref.sport]
        now = self._clock.now()
        was_stale = (
            self._health.last_success is not None
            and now - self._health.last_success > timedelta(seconds=self._polling.stale_after_seconds)
        )
        try:
            game = await call_with_retry(
                lambda: provider.get_game(ref.game_id),
                what=f"{ref.sport} game {ref.game_id}",
                timeout=self._polling.request_timeout_seconds,
                retries=self._polling.max_retries,
                sleep=self._sleep,
            )
        except ProviderError as exc:
            self._health.failures += 1
            self._health.last_error = str(exc)
            log.warning("could not update %s: %s (failure #%d)", ref.game_id, exc,
                        self._health.failures)
            return

        self._game = game
        self._health = _Health(last_success=self._clock.now())
        self._update_catalog_entry(game)
        if was_stale:
            log.info("data recovered after outage; re-synchronizing %s without celebrations",
                     game.id)
        for event in self._tracker.update(game, resync=was_stale):
            await self._bus.publish(event)

    async def _refresh_catalogs(self) -> None:
        self._catalog_dirty = False
        for sport in self._order:
            entry = self._catalog[sport]
            provider = self._providers[sport]
            entry.fetched_at = self._clock.now()
            try:
                entry.games = await call_with_retry(
                    provider.list_games,
                    what=f"{sport} schedule",
                    timeout=self._polling.request_timeout_seconds,
                    retries=self._polling.max_retries,
                    sleep=self._sleep,
                )
                entry.health = _Health(last_success=self._clock.now())
            except ProviderError as exc:
                # Keep the previous list; it is better than nothing for selection.
                entry.health.failures += 1
                entry.health.last_error = str(exc)
                log.warning("could not refresh %s schedule: %s", sport, exc)

    def _catalog_due(self, now: datetime) -> bool:
        if self._catalog_dirty:
            return True
        interval = timedelta(seconds=self._polling.schedule_refresh_seconds)
        return any(c.fetched_at is None or now - c.fetched_at >= interval
                   for c in self._catalog.values())

    def _next_delay(self) -> float:
        p = self._polling
        if self._choice is None:
            return p.idle_interval_seconds
        # Poll quickly while live, or while we don't know the game's state yet.
        urgent = self._game is None or self._game.status.is_live
        base = p.live_interval_seconds if urgent else p.idle_interval_seconds
        if self._health.failures:
            backoff = p.live_interval_seconds * 2 ** (min(self._health.failures, 10) - 1)
            return min(p.max_backoff_seconds, max(base, backoff))
        return base

    def _find_in_catalog(self, ref: GameRef) -> Game | None:
        entry = self._catalog.get(ref.sport)
        return next((g for g in entry.games if g.id == ref.game_id), None) if entry else None

    def _update_catalog_entry(self, game: Game) -> None:
        entry = self._catalog.get(game.sport)
        if entry is not None:
            entry.games = [game if g.id == game.id else g for g in entry.games]

    def _data_health(self, h: _Health, now: datetime, source: DataSource) -> DataHealth:
        return DataHealth(
            freshness=h.freshness(now, timedelta(seconds=self._polling.stale_after_seconds)),
            source=source,
            last_success=h.last_success,
            last_error=h.last_error,
            consecutive_failures=h.failures,
        )

    def _notify(self) -> None:
        view = self.view()
        for listener in list(self._listeners):
            try:
                listener(view)
            except Exception:
                log.exception("view listener failed")
