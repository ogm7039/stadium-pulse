from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from stadium_pulse.core.game_selection import Reason, Selection, choose_auto
from stadium_pulse.core.persistence import JsonStore
from stadium_pulse.models import GameRef, GameStatus, Sport
from tests.helpers import T0, make_game

HOLD = timedelta(minutes=90)
ORDER = [Sport.NHL, Sport.NFL]
FAVS = {Sport.NHL: ["BOS"], Sport.NFL: []}


def g(gid: str, status: GameStatus, away: str = "NYR", home: str = "MTL",
      start_h: float = 0, sport: Sport = Sport.NHL):  # noqa: ANN201
    return make_game(gid, sport=sport, away=away, home=home, status=status,
                     start=T0 + timedelta(hours=start_h))


def pick(catalog: dict, current: GameRef | None = None, favs: dict = FAVS):  # noqa: ANN201
    return choose_auto(catalog, ORDER, favs, T0, HOLD, current=current)


def test_favorite_live_beats_other_live() -> None:
    choice = pick({Sport.NHL: [g("other", GameStatus.IN_PROGRESS),
                               g("fav", GameStatus.IN_PROGRESS, away="BOS", home="TOR")]})
    assert (choice.ref.game_id, choice.reason) == ("fav", Reason.FAVORITE_LIVE)


def test_any_live_when_favorite_not_playing() -> None:
    choice = pick({Sport.NHL: [g("later", GameStatus.SCHEDULED, away="BOS", home="TOR", start_h=2),
                               g("now", GameStatus.BREAK)]})
    assert (choice.ref.game_id, choice.reason) == ("now", Reason.LIVE)


def test_falls_back_to_other_sport_when_primary_idle() -> None:
    nfl = g("nfl1", GameStatus.IN_PROGRESS, sport=Sport.NFL)
    choice = pick({Sport.NHL: [g("final", GameStatus.FINAL, start_h=-10)], Sport.NFL: [nfl]})
    assert choice.ref == GameRef(sport=Sport.NFL, game_id="nfl1")


def test_primary_sport_live_preferred_over_fallback_sport_live() -> None:
    choice = pick({Sport.NFL: [g("nfl1", GameStatus.IN_PROGRESS, sport=Sport.NFL)],
                   Sport.NHL: [g("nhl1", GameStatus.IN_PROGRESS)]})
    assert choice.ref.sport is Sport.NHL


def test_recent_favorite_final_then_upcoming() -> None:
    recent = g("recent", GameStatus.FINAL, away="BOS", home="TOR", start_h=-3)
    old = g("old", GameStatus.FINAL, away="BOS", home="TOR", start_h=-30)
    upcoming = g("soon", GameStatus.SCHEDULED, start_h=1)
    assert pick({Sport.NHL: [old, recent, upcoming]}).reason is Reason.FAVORITE_RECENT_FINAL
    choice = pick({Sport.NHL: [old, upcoming]})
    assert (choice.ref.game_id, choice.reason) == ("soon", Reason.UPCOMING)


def test_upcoming_favorite_preferred_and_soonest_first() -> None:
    games = [g("a", GameStatus.SCHEDULED, start_h=1), g("b", GameStatus.SCHEDULED, start_h=5,
             away="BOS", home="TOR"), g("c", GameStatus.SCHEDULED, start_h=3, away="BOS",
             home="TOR")]
    choice = pick({Sport.NHL: games})
    assert (choice.ref.game_id, choice.reason) == ("c", Reason.FAVORITE_UPCOMING)


def test_sticky_within_tier() -> None:
    games = [g("x", GameStatus.IN_PROGRESS), g("y", GameStatus.IN_PROGRESS)]
    current = GameRef(sport=Sport.NHL, game_id="y")
    assert pick({Sport.NHL: games}, current=current).ref == current


def test_nothing_to_show() -> None:
    assert pick({Sport.NHL: [], Sport.NFL: []}) is None


def test_manual_selection_requires_game() -> None:
    with pytest.raises(ValidationError):
        Selection(mode="manual")


def test_selection_persistence(tmp_path: Path) -> None:
    store = JsonStore(tmp_path / "state" / "selection.json", Selection)
    assert store.load(Selection()).mode == "auto"
    chosen = Selection(mode="manual", game=GameRef(sport=Sport.MLB, game_id="mlb-lad-sf"))
    store.save(chosen)
    assert JsonStore(store.path, Selection).load(Selection()) == chosen
    assert [p.name for p in store.path.parent.iterdir()] == ["selection.json"]


def test_corrupt_selection_file_falls_back(tmp_path: Path) -> None:
    path = tmp_path / "selection.json"
    path.write_text("{not json")
    assert JsonStore(path, Selection).load(Selection()) == Selection()
    path.write_text('{"mode": "manual"}')
    assert JsonStore(path, Selection).load(Selection()) == Selection()
