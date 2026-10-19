"""Hockey edition: one goal lamp per team."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

from stadium_pulse.core.clock import Clock
from stadium_pulse.core.events import Event, GoalScored
from stadium_pulse.core.orchestrator import GameView
from stadium_pulse.lighting.base import ChannelSpec, LightingFrame
from stadium_pulse.models import Side, Sport

LAMP = {Side.HOME: "goal_home", Side.AWAY: "goal_away"}


class HockeyLighting:
    channels = [
        ChannelSpec("goal_away", "lamp", "Away goal lamp"),
        ChannelSpec("goal_home", "lamp", "Home goal lamp"),
    ]

    def __init__(self, clock: Clock, goal_light_seconds: Callable[[], float]) -> None:
        self._clock = clock
        self._seconds = goal_light_seconds
        self._view: GameView | None = None
        self._lit_until: dict[Side, datetime] = {}

    def on_view(self, view: GameView) -> None:
        if self._view is not None and view.ref != self._view.ref:
            self.reset()
        self._view = view

    def on_event(self, event: Event) -> None:
        view = self._view
        if not isinstance(event, GoalScored) or view is None or view.ref is None:
            return
        if (event.sport, event.game_id) != (Sport.NHL, view.ref.game_id):
            return
        self._light(event.side)

    def effects(self) -> list[str]:
        return ["goal_away", "goal_home"]

    def trigger(self, effect: str) -> None:
        sides = {v: k for k, v in LAMP.items()}
        if effect not in sides:
            raise ValueError(f"unknown hockey effect {effect!r}")
        self._light(sides[effect])

    def reset(self) -> None:
        self._lit_until.clear()

    def frame(self, now: datetime) -> LightingFrame:
        return LightingFrame(
            lamps={LAMP[side]: side in self._lit_until and now < self._lit_until[side]
                   for side in Side}
        )

    def _light(self, side: Side) -> None:
        # A second goal while the lamp is on simply extends it (no re-trigger flicker).
        self._lit_until[side] = self._clock.now() + timedelta(seconds=self._seconds())
