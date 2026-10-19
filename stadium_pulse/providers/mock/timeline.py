"""Small helper for writing mock scenarios as a sequence of state changes."""

from __future__ import annotations

from typing import Any

from stadium_pulse.models import Game, ScoringPlay, Side


class Timeline:
    """Builds a list of validated ``Game`` snapshots, each derived from the last."""

    def __init__(self, first: Game) -> None:
        self.frames: list[Game] = [first]

    @property
    def last(self) -> Game:
        return self.frames[-1]

    def step(
        self,
        label: str | None = None,
        *,
        details: dict[str, Any] | None = None,
        play: ScoringPlay | None = None,
        add_play_points: bool = True,
        **changes: Any,
    ) -> Timeline:
        """Append a snapshot.

        ``details`` is merged into the previous sport details. A ``play`` is
        appended to ``scoring_plays`` and, unless ``add_play_points`` is False
        (provider lag scenarios), its points are added to the score.
        """
        data = self.last.model_dump()
        data.update(changes)
        if label is not None:
            data["status_detail"] = label
        if details is not None:
            data["details"] = {**(data["details"] or {}), **details}
        if play is not None:
            data["scoring_plays"] = [*(data["scoring_plays"] or []), play.model_dump()]
            score_key = "home_score" if play.side is Side.HOME else "away_score"
            if add_play_points and score_key not in changes:
                data[score_key] = (data[score_key] or 0) + play.points
        self.frames.append(Game.model_validate(data))
        return self
