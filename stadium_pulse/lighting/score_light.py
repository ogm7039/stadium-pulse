"""The red score light: a short alert when the score of a favorite's game goes up.

Every box has one light, and it reacts to any sport the same way: a goal, a
touchdown, a field goal, an extra point, a run, by either team. The pattern is a
small alert, not a show: three quick flashes, then about three seconds on, then off.

Only the game on screen counts, and only if one of the favorite teams is playing
in it (owner, 2026-12-14): other games are shown quietly. A score that goes *down*
(a goal called back) stays dark: the screen quietly shows the corrected score.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime

from stadium_pulse.core.clock import Clock
from stadium_pulse.core.events import Event, ScoreChanged
from stadium_pulse.core.game_selection import is_favorite
from stadium_pulse.core.orchestrator import GameView
from stadium_pulse.lighting.base import ChannelSpec, LightingFrame
from stadium_pulse.models import Sport

FavoritesFn = Callable[[], Mapping[Sport, Sequence[str]]]

LAMP = "score"
EFFECT = "score"

# (seconds, on?) steps: FLASH FLASH FLASH HOLD, then off.
FLASH_SECONDS = 0.3
HOLD_SECONDS = 3.0
PATTERN: tuple[tuple[float, bool], ...] = (
    (FLASH_SECONDS, True), (FLASH_SECONDS, False),
    (FLASH_SECONDS, True), (FLASH_SECONDS, False),
    (FLASH_SECONDS, True), (FLASH_SECONDS, False),
    (HOLD_SECONDS, True),
)
PATTERN_SECONDS = sum(seconds for seconds, _ in PATTERN)


def lamp_on(elapsed: float) -> bool:
    """Whether the light is on ``elapsed`` seconds into the pattern."""
    if elapsed < 0:
        return False
    for seconds, on in PATTERN:
        if elapsed < seconds:
            return on
        elapsed -= seconds
    return False


def is_score_increase(event: ScoreChanged) -> bool:
    """Up for either team and down for neither (a correction stays silent)."""
    return not event.correction and (event.home_score > event.previous_home
                                     or event.away_score > event.previous_away)


class ScoreLight:
    channels = [ChannelSpec(LAMP, "lamp", "Score light")]

    def __init__(self, clock: Clock, favorites: FavoritesFn) -> None:
        self._clock = clock
        self._favorites = favorites  # read on every score, so settings changes apply at once
        self._view: GameView | None = None
        self._started: datetime | None = None

    def on_view(self, view: GameView) -> None:
        if self._view is not None and view.ref != self._view.ref:
            self.reset()  # a new game on screen: don't finish the old game's alert
        self._view = view

    def on_event(self, event: Event) -> None:
        view = self._view
        if not isinstance(event, ScoreChanged) or view is None or view.ref is None:
            return
        if (event.sport, event.game_id) != (view.ref.sport, view.ref.game_id):
            return
        if view.game is None or not is_favorite(view.game, self._favorites()):
            return
        if is_score_increase(event):
            self._start()

    def effects(self) -> list[str]:
        return [EFFECT]

    def trigger(self, effect: str) -> None:
        if effect != EFFECT:
            raise ValueError(f"unknown effect {effect!r}")
        self._start()

    def reset(self) -> None:
        self._started = None

    def frame(self, now: datetime) -> LightingFrame:
        on = False
        if self._started is not None:
            on = lamp_on((now - self._started).total_seconds())
        return LightingFrame(lamps={LAMP: on})

    def _start(self) -> None:
        # Another score during the alert starts the pattern again.
        self._started = self._clock.now()
