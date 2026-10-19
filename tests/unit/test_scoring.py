from __future__ import annotations

from stadium_pulse.core.scoring import ScoringReconciler
from stadium_pulse.models import ScoreKind, ScoringPlay, Side
from tests.helpers import make_game


def goal(n: int, side: Side = Side.HOME, points: int = 1) -> ScoringPlay:
    return ScoringPlay(id=f"g{n}", side=side, kind=ScoreKind.GOAL, points=points)


def snap(home: int | None, away: int | None, plays: tuple | None = ()):  # noqa: ANN201
    return make_game(home_score=home, away_score=away, scoring_plays=plays)


def test_baseline_plays_and_score_are_not_celebrated() -> None:
    r = ScoringReconciler(snap(2, 1, (goal(1), goal(2), goal(3, Side.AWAY))))
    assert r.update(snap(2, 1, (goal(1), goal(2), goal(3, Side.AWAY)))) == []


def test_confirmed_goal_once() -> None:
    r = ScoringReconciler(snap(0, 0))
    first = r.update(snap(1, 0, (goal(1),)))
    assert [(a.side, a.confirmed) for a in first] == [(Side.HOME, True)]
    assert r.update(snap(1, 0, (goal(1),))) == []


def test_score_before_play_is_inferred_then_not_repeated() -> None:
    r = ScoringReconciler(snap(0, 0))
    lag = r.update(snap(1, 0, ()))
    assert [(a.side, a.points, a.confirmed) for a in lag] == [(Side.HOME, 1, False)]
    assert r.update(snap(1, 0, (goal(1),))) == []


def test_play_before_score_is_celebrated_once() -> None:
    r = ScoringReconciler(snap(0, 0))
    assert [a.confirmed for a in r.update(snap(0, 0, (goal(1),)))] == [True]
    assert r.update(snap(1, 0, (goal(1),))) == []


def test_provider_without_plays_infers_from_score() -> None:
    r = ScoringReconciler(snap(0, 0, None))
    out = r.update(snap(0, 2, None))
    assert [(a.side, a.points, a.confirmed) for a in out] == [(Side.AWAY, 2, False)]


def test_disallowed_goal_then_new_goal_still_celebrates() -> None:
    r = ScoringReconciler(snap(0, 0))
    assert len(r.update(snap(1, 0, ()))) == 1  # inferred
    assert r.update(snap(0, 0, ())) == []  # overturned: no celebration
    again = r.update(snap(1, 0, ()))
    assert [a.confirmed for a in again] == [False]


def test_missing_score_is_ignored_not_zeroed() -> None:
    r = ScoringReconciler(snap(3, 2))
    assert r.update(snap(None, None)) == []
    assert r.update(snap(3, 2)) == []


def test_unknown_baseline_score_adopts_first_known() -> None:
    r = ScoringReconciler(snap(None, None, (goal(1),)))
    assert r.update(snap(1, 0, (goal(1),))) == []
    assert len(r.update(snap(2, 0, (goal(1), goal(2))))) == 1


def test_combined_touchdown_and_try_lag() -> None:
    td = ScoringPlay(id="td", side=Side.HOME, kind=ScoreKind.TOUCHDOWN, points=6)
    xp = ScoringPlay(id="xp", side=Side.HOME, kind=ScoreKind.EXTRA_POINT, points=1)
    r = ScoringReconciler(snap(0, 0))
    assert [a.points for a in r.update(snap(7, 0, ()))] == [7]
    assert r.update(snap(7, 0, (td,))) == []
    assert r.update(snap(7, 0, (td, xp))) == []
