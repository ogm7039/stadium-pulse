from __future__ import annotations

from collections.abc import Hashable, Sequence
from datetime import datetime

from stadium_pulse.core.events import (
    Event,
    FieldGoalScored,
    FieldPositionChanged,
    PeriodChanged,
    PossessionChanged,
    TouchdownScored,
)
from stadium_pulse.core.scoring import Attribution
from stadium_pulse.models import FootballDetails, Game, ScoreKind, Side, Sport

# Unexplained score deltas we are willing to interpret: 6/7/8 = touchdown
# (with or without a try), 3 = field goal. Anything else is only a score change.
INFERRED_TOUCHDOWN = {6, 7, 8}
INFERRED_FIELD_GOAL = {3}


class FootballRules:
    sport = Sport.NFL

    def scoring_events(self, game: Game, scores: Sequence[Attribution], at: datetime) -> list[Event]:
        events: list[Event] = []
        for score in scores:
            common = dict(game_id=game.id, sport=game.sport, at=at, side=score.side)
            if score.play is not None:
                common.update(confirmed=True, play_id=score.play.id)
                if score.play.kind is ScoreKind.TOUCHDOWN:
                    events.append(TouchdownScored(**common))
                elif score.play.kind is ScoreKind.FIELD_GOAL:
                    events.append(FieldGoalScored(**common))
            elif score.points in INFERRED_TOUCHDOWN:
                events.append(TouchdownScored(**common, confirmed=False))
            elif score.points in INFERRED_FIELD_GOAL:
                events.append(FieldGoalScored(**common, confirmed=False))
        return events

    def observe(self, game: Game) -> dict[str, Hashable | None]:
        d = game.details if isinstance(game.details, FootballDetails) else None
        if d is None:
            return {"period": None, "possession": None, "ball": None}
        return {
            "period": d.quarter,
            "possession": d.possession,
            "ball": d.ball_yards_from_home_goal,
        }

    def change_event(
        self, key: str, old: Hashable, new: Hashable, game: Game, at: datetime
    ) -> Event | None:
        common = dict(game_id=game.id, sport=game.sport, at=at)
        if key == "period":
            return PeriodChanged(**common, period=new, previous=old)
        if key == "possession":
            return PossessionChanged(**common, possession=Side(new), previous=Side(old))
        if key == "ball":
            return FieldPositionChanged(**common, yards_from_home_goal=new, previous=old)
        return None
