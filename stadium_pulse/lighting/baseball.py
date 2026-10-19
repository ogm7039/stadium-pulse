"""Baseball edition: one lamp per base, plus an optional home-run strip."""

from __future__ import annotations

from datetime import datetime, timedelta

from stadium_pulse.config import BaseballLightingConfig
from stadium_pulse.core.clock import Clock
from stadium_pulse.core.events import Event, RunsScored
from stadium_pulse.core.orchestrator import GameView
from stadium_pulse.display.framebuffer import BLACK
from stadium_pulse.display.layouts.common import side_color
from stadium_pulse.lighting.base import ChannelSpec, Held, LightingFrame
from stadium_pulse.lighting.effects import StripEffect
from stadium_pulse.models import BaseballDetails, Game, Side, Sport

BASES = ("first", "second", "third")
STRIP = "home_run"


class BaseballLighting:
    def __init__(self, clock: Clock, config: BaseballLightingConfig,
                 hold_unknown_seconds: float) -> None:
        self._clock = clock
        self._config = config
        hold = timedelta(seconds=hold_unknown_seconds)
        self._bases: dict[str, Held[bool]] = {b: Held(hold) for b in BASES}
        self.channels = [ChannelSpec(f"base_{b}", "lamp", f"{b.title()} base") for b in BASES]
        if config.home_run_strip_leds:
            self.channels.append(ChannelSpec(STRIP, "strip", "Home run strip",
                                             config.home_run_strip_leds))
        self._view: GameView | None = None
        self._game: Game | None = None
        self._effect: StripEffect | None = None

    def on_view(self, view: GameView) -> None:
        if self._view is not None and view.ref != self._view.ref:
            self.reset()
            for held in self._bases.values():
                held.clear()
        self._view = view
        game = view.game
        self._game = game if game is not None and game.sport is Sport.MLB else None
        details = self._game.details if self._game else None
        if isinstance(details, BaseballDetails):
            now = self._clock.now()
            if details.between_halves or (details.outs == 3):
                # Half-inning over: runners are definitively gone.
                for held in self._bases.values():
                    held.update(False, now)
            elif details.bases is not None:
                for name in BASES:
                    self._bases[name].update(getattr(details.bases, name), now)

    def on_event(self, event: Event) -> None:
        if not isinstance(event, RunsScored) or self._game is None:
            return
        if event.game_id == self._game.id and event.home_run:
            self._celebrate(event.side)

    def effects(self) -> list[str]:
        return ["home_run_home", "home_run_away"] if self._config.home_run_strip_leds else []

    def trigger(self, effect: str) -> None:
        if effect not in self.effects():
            raise ValueError(f"unknown baseball effect {effect!r}")
        self._celebrate(Side.HOME if effect.endswith("home") else Side.AWAY)

    def reset(self) -> None:
        self._effect = None

    def frame(self, now: datetime) -> LightingFrame:
        live = self._game is not None and self._game.status.is_live
        lamps = {f"base_{b}": bool(live and self._bases[b].get(now)) for b in BASES}
        strips = {}
        if self._config.home_run_strip_leds:
            n = self._config.home_run_strip_leds
            effect = self._effect
            strips[STRIP] = effect.render(n, now) if effect and effect.active(now) else (BLACK,) * n
        return LightingFrame(lamps=lamps, strips=strips)

    def _celebrate(self, side: Side) -> None:
        color = side_color(self._game, side) if self._game else (255, 255, 255)
        self._effect = StripEffect("rainbow", color, self._clock.now(),
                                   self._config.celebration_seconds)
