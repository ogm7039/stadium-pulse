"""Football edition: [end zone][field LEDs][end zone] position strip."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

from stadium_pulse.config import FootballLightingConfig
from stadium_pulse.core.clock import Clock
from stadium_pulse.core.events import Event, FieldGoalScored, TouchdownScored
from stadium_pulse.core.orchestrator import GameView
from stadium_pulse.display.framebuffer import BLACK, FIELD_GREEN, RGB, WHITE, YELLOW
from stadium_pulse.display.layouts.common import side_color
from stadium_pulse.lighting.base import ChannelSpec, Held, LightingFrame
from stadium_pulse.lighting.effects import StripEffect
from stadium_pulse.models import FootballDetails, Game, Side, Sport
from stadium_pulse.sports.football.field import (
    Orientation,
    StripLayout,
    ball_markers,
    left_end_zone_owner,
)

STRIP = "field"


class FootballLighting:
    def __init__(
        self,
        clock: Clock,
        config: FootballLightingConfig,
        hold_unknown_seconds: float,
        orientation: Callable[[], Orientation],
    ) -> None:
        self._clock = clock
        self._config = config
        self._orientation = orientation
        self.layout = StripLayout(config.field_leds, config.endzone_leds)
        self.channels = [ChannelSpec(STRIP, "strip", "Field position", self.layout.total)]
        self._view: GameView | None = None
        self._game: Game | None = None
        self._spot: Held[FootballDetails] = Held(timedelta(seconds=hold_unknown_seconds))
        self._effect: StripEffect | None = None

    def on_view(self, view: GameView) -> None:
        if self._view is not None and view.ref != self._view.ref:
            self.reset()
            self._spot.clear()
        self._view = view
        game = view.game
        self._game = game if game is not None and game.sport is Sport.NFL else None
        if self._game is not None and isinstance(self._game.details, FootballDetails):
            d = self._game.details
            if d.ball_yards_from_home_goal is not None:
                self._spot.update(d, self._clock.now())

    def on_event(self, event: Event) -> None:
        if not isinstance(event, TouchdownScored | FieldGoalScored) or self._game is None:
            return
        if event.game_id != self._game.id:
            return
        self._celebrate(event.side, "chase" if isinstance(event, TouchdownScored) else "flash")

    def effects(self) -> list[str]:
        return ["touchdown_home", "touchdown_away", "field_goal_home", "field_goal_away"]

    def trigger(self, effect: str) -> None:
        if effect not in self.effects():
            raise ValueError(f"unknown football effect {effect!r}")
        side = Side.HOME if effect.endswith("home") else Side.AWAY
        self._celebrate(side, "chase" if effect.startswith("touchdown") else "flash")

    def reset(self) -> None:
        self._effect = None

    def frame(self, now: datetime) -> LightingFrame:
        n = self.layout.total
        if self._effect is not None and self._effect.active(now):
            return LightingFrame(strips={STRIP: self._effect.render(n, now)})
        game = self._game
        if game is None or not game.status.is_live:
            return LightingFrame(strips={STRIP: (BLACK,) * n})

        pixels: list[RGB] = [BLACK] * n
        for i in self.layout.field:
            pixels[i] = FIELD_GREEN
        details = self._spot.get(now)
        orientation = self._orientation()
        possession = Side(details.possession) if details and details.possession else None
        left = left_end_zone_owner(orientation, possession)
        if left is not None:
            for i in self.layout.left_end_zone:
                pixels[i] = side_color(game, left)
            for i in self.layout.right_end_zone:
                pixels[i] = side_color(game, left.other)
        markers = ball_markers(details, self.layout, orientation)
        if markers.first_down is not None and self._config.show_first_down_marker:
            pixels[markers.first_down] = YELLOW
        if markers.ball is not None:
            pixels[markers.ball] = WHITE
        return LightingFrame(strips={STRIP: tuple(pixels)})

    def _celebrate(self, side: Side, kind: str) -> None:
        color = side_color(self._game, side) if self._game else WHITE
        self._effect = StripEffect(kind, color, self._clock.now(),  # type: ignore[arg-type]
                                   self._config.celebration_seconds)
