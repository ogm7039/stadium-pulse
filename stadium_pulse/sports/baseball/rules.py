from __future__ import annotations

from collections.abc import Hashable, Sequence
from datetime import datetime

from stadium_pulse.core.events import BaseOccupancyChanged, Event, InningChanged, RunsScored
from stadium_pulse.core.scoring import Attribution
from stadium_pulse.models import BaseballDetails, Game, ScoreKind, Sport

MAX_INFERRED_RUNS = 4  # a grand slam; larger unexplained jumps are not celebrated


class BaseballRules:
    sport = Sport.MLB

    def scoring_events(self, game: Game, scores: Sequence[Attribution], at: datetime) -> list[Event]:
        events: list[Event] = []
        for score in scores:
            if score.points <= 0:
                continue
            common = dict(game_id=game.id, sport=game.sport, at=at, side=score.side,
                          runs=score.points)
            if score.play is not None:
                events.append(RunsScored(**common, confirmed=True, play_id=score.play.id,
                                         home_run=score.play.kind is ScoreKind.HOME_RUN))
            elif score.points <= MAX_INFERRED_RUNS:
                events.append(RunsScored(**common, confirmed=False, home_run=None))
        return events

    def observe(self, game: Game) -> dict[str, Hashable | None]:
        d = game.details if isinstance(game.details, BaseballDetails) else None
        if d is None:
            return {"inning": None, "bases": None}
        inning = (d.inning, d.half) if d.inning is not None and d.half is not None else None
        # Only compare complete base states; a partially known state is not a change.
        bases = d.bases if d.bases is not None and d.bases.fully_known else None
        return {"inning": inning, "bases": bases}

    def change_event(
        self, key: str, old: Hashable, new: Hashable, game: Game, at: datetime
    ) -> Event | None:
        common = dict(game_id=game.id, sport=game.sport, at=at)
        if key == "inning":
            inning, half = new  # type: ignore[misc]
            return InningChanged(**common, inning=inning, half=half)
        if key == "bases":
            return BaseOccupancyChanged(**common, bases=new, previous=old)
        return None
