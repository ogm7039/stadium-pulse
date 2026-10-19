"""Interface each sport implements for event detection."""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from datetime import datetime
from typing import Protocol

from stadium_pulse.core.events import Event
from stadium_pulse.core.scoring import Attribution
from stadium_pulse.models import Game, Sport


class SportRules(Protocol):
    sport: Sport

    def scoring_events(self, game: Game, scores: Sequence[Attribution], at: datetime) -> list[Event]:
        """Turn reconciled score attributions into sport-specific events."""
        ...

    def observe(self, game: Game) -> dict[str, Hashable | None]:
        """Values to watch for changes. ``None`` = unknown right now (ignored)."""
        ...

    def change_event(
        self, key: str, old: Hashable, new: Hashable, game: Game, at: datetime
    ) -> Event | None:
        """Event for a watched value that changed from one known value to another."""
        ...
