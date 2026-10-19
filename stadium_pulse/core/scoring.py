"""Reconciles score changes with provider scoring plays.

Goal: celebrate every score exactly once, preferring confirmed plays, without
false celebrations when the provider's score and play list update out of sync.

Per side we track, relative to a baseline snapshot:

* ``gain``            - score now minus baseline score
* ``confirmed``       - points of listed plays that were not in the baseline
* ``inferred_open``   - points already celebrated as *inferred* whose play has
                        not shown up yet

A new play first "pays off" an open inferred credit (no second celebration).
Any remaining ``gain - confirmed - inferred_open`` > 0 is celebrated as
inferred. Plays that arrive *before* the score updates simply make that
remainder negative, so the later score bump celebrates nothing.
"""

from __future__ import annotations

from dataclasses import dataclass

from stadium_pulse.models import Game, ScoringPlay, Side


@dataclass(frozen=True)
class Attribution:
    side: Side
    points: int
    play: ScoringPlay | None  # None = inferred from the score difference

    @property
    def confirmed(self) -> bool:
        return self.play is not None


class ScoringReconciler:
    def __init__(self, baseline: Game) -> None:
        self._baseline_ids = {p.id for p in baseline.scoring_plays or ()}
        self._handled_ids: set[str] = set()
        self._baseline_score: dict[Side, int | None] = {s: baseline.score(s) for s in Side}
        self._inferred_open: dict[Side, int] = {s: 0 for s in Side}

    def update(self, game: Game) -> list[Attribution]:
        plays = game.scoring_plays or ()
        for side in Side:
            # First time this side's score is known: adopt it as the baseline
            # together with any plays already listed for that side.
            if self._baseline_score[side] is None and game.score(side) is not None:
                self._baseline_score[side] = game.score(side)
                self._baseline_ids |= {p.id for p in plays if p.side is side}

        new_plays = [p for p in plays if p.id not in self._baseline_ids]
        result: list[Attribution] = []
        for play in new_plays:
            if play.id in self._handled_ids:
                continue
            self._handled_ids.add(play.id)
            if 0 < play.points <= self._inferred_open[play.side]:
                # Late confirmation of something already celebrated.
                self._inferred_open[play.side] -= play.points
                continue
            result.append(Attribution(play.side, play.points, play))

        for side in Side:
            score, base = game.score(side), self._baseline_score[side]
            if score is None or base is None:
                continue
            gain = score - base
            confirmed = sum(p.points for p in new_plays if p.side is side)
            # Score corrections (disallowed goals) shrink what can still be open.
            self._inferred_open[side] = max(0, min(self._inferred_open[side], gain - confirmed))
            unexplained = gain - confirmed - self._inferred_open[side]
            if unexplained > 0:
                self._inferred_open[side] += unexplained
                result.append(Attribution(side, unexplained, None))
        return result
