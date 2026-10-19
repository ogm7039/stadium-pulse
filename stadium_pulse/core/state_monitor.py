"""Turns a stream of snapshots for one game into a stream of events."""

from __future__ import annotations

from collections.abc import Hashable, Mapping

from stadium_pulse.core.events import BreakStarted, Event, GameFinal, GameStarted, ScoreChanged
from stadium_pulse.core.scoring import ScoringReconciler
from stadium_pulse.models import Game, GameStatus, Sport
from stadium_pulse.sports.base import SportRules


class GameTracker:
    """Detects meaningful changes between successive snapshots of the selected game.

    * The first snapshot of a game is a **baseline**: no events, so selecting a
      game (or restarting the app) never triggers a celebration.
    * ``resync=True`` re-baselines too; the orchestrator uses it after a data
      outage, so goals scored while we were offline are not celebrated late.
    * Identical snapshots produce no events (idempotent).
    * Values that go missing (``None``) are ignored rather than treated as a
      change; the next known value is compared with the last known one.
    """

    def __init__(self, rules: Mapping[Sport, SportRules]) -> None:
        self._rules = rules
        self._key: tuple[Sport, str] | None = None
        self.reset()

    def reset(self) -> None:
        self._key = None
        self._status: GameStatus | None = None
        self._scores: tuple[int, int] | None = None
        self._known: dict[str, Hashable] = {}
        self._scoring: ScoringReconciler | None = None

    @property
    def tracking(self) -> tuple[Sport, str] | None:
        return self._key

    def update(self, game: Game, *, resync: bool = False) -> list[Event]:
        rules = self._rules[game.sport]
        if resync or self._key != (game.sport, game.id) or self._scoring is None:
            self._baseline(game, rules)
            return []

        at = game.fetched_at
        common = dict(game_id=game.id, sport=game.sport, at=at)
        events: list[Event] = []

        status = game.status if game.status is not GameStatus.UNKNOWN else None
        if status is not None and status != self._status:
            previous = self._status
            if previous is not None and previous.is_upcoming and status.is_live:
                events.append(GameStarted(**common))
            if status is GameStatus.BREAK:
                events.append(BreakStarted(**common, label=game.status_detail))

        if game.home_score is not None and game.away_score is not None:
            scores = (game.home_score, game.away_score)
            if self._scores is not None and scores != self._scores:
                events.append(ScoreChanged(**common, home_score=scores[0], away_score=scores[1],
                                           previous_home=self._scores[0],
                                           previous_away=self._scores[1]))
            self._scores = scores

        events.extend(rules.scoring_events(game, self._scoring.update(game), at))

        for key, value in rules.observe(game).items():
            if value is None:
                continue
            old = self._known.get(key)
            if old is not None and old != value:
                event = rules.change_event(key, old, value, game, at)
                if event is not None:
                    events.append(event)
            self._known[key] = value

        if status is GameStatus.FINAL and self._status is not GameStatus.FINAL:
            events.append(GameFinal(**common, home_score=game.home_score,
                                    away_score=game.away_score))
        if status is not None:
            self._status = status
        return events

    def _baseline(self, game: Game, rules: SportRules) -> None:
        self.reset()
        self._key = (game.sport, game.id)
        self._status = game.status if game.status is not GameStatus.UNKNOWN else None
        if game.home_score is not None and game.away_score is not None:
            self._scores = (game.home_score, game.away_score)
        self._known = {k: v for k, v in rules.observe(game).items() if v is not None}
        self._scoring = ScoringReconciler(game)
