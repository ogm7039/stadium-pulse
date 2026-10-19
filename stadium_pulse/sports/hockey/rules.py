from __future__ import annotations

from collections.abc import Hashable, Sequence
from datetime import datetime

from stadium_pulse.core.events import Event, GoalScored, PeriodChanged
from stadium_pulse.core.scoring import Attribution
from stadium_pulse.models import Game, HockeyDetails, ScoreKind, Sport

# An unexplained jump bigger than this is more likely a data glitch or a long
# gap than something worth a celebration.
MAX_INFERRED_GOALS = 2


class HockeyRules:
    sport = Sport.NHL

    def scoring_events(self, game: Game, scores: Sequence[Attribution], at: datetime) -> list[Event]:
        events: list[Event] = []
        for score in scores:
            common = dict(game_id=game.id, sport=game.sport, at=at, side=score.side)
            if score.play is not None:
                if score.play.kind is ScoreKind.GOAL and score.points > 0:
                    events.append(GoalScored(**common, confirmed=True, play_id=score.play.id))
            elif 1 <= score.points <= MAX_INFERRED_GOALS:
                events.append(GoalScored(**common, confirmed=False, goals=score.points))
        return events

    def observe(self, game: Game) -> dict[str, Hashable | None]:
        d = game.details if isinstance(game.details, HockeyDetails) else None
        return {"period": d.period if d else None}

    def change_event(
        self, key: str, old: Hashable, new: Hashable, game: Game, at: datetime
    ) -> Event | None:
        if key == "period":
            return PeriodChanged(game_id=game.id, sport=game.sport, at=at, period=new, previous=old)
        return None
