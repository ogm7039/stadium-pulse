from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from stadium_pulse.core.game_selection import Reason, Selection, choose_auto
from stadium_pulse.core.persistence import JsonStore
from stadium_pulse.models import GameRef, GameStatus, Sport
from tests.helpers import T0, make_game

HOLD = timedelta(minutes=180)
ORDER = [Sport.NHL, Sport.NFL, Sport.MLB]
# One favorite per sport; NYR and MTL are nobody's favorite.
FAVS = {Sport.NHL: ["BOS"], Sport.NFL: ["TOR"], Sport.MLB: ["BOS"]}
FAV_TEAM = {Sport.NHL: "BOS", Sport.NFL: "TOR", Sport.MLB: "BOS"}

LIVE, SCHED, FINAL = GameStatus.IN_PROGRESS, GameStatus.SCHEDULED, GameStatus.FINAL


def g(gid: str, status: GameStatus, sport: Sport = Sport.NHL, fav: bool = False,
      start_h: float = 0):  # noqa: ANN201
    away = FAV_TEAM[sport] if fav else "NYR"
    return make_game(gid, sport=sport, away=away, home="MTL", status=status,
                     start=T0 + timedelta(hours=start_h))


def pick(*games, current: GameRef | None = None):  # noqa: ANN201, ANN002
    catalog: dict = {}
    for game in games:
        catalog.setdefault(game.sport, []).append(game)
    return choose_auto(catalog, ORDER, FAVS, T0, HOLD, current=current)


def shown(*games, current: GameRef | None = None) -> tuple[str, Reason] | None:  # noqa: ANN002
    choice = pick(*games, current=current)
    return None if choice is None else (choice.ref.game_id, choice.reason)


# -- the owner's order, step by step ---------------------------------------------

def test_favorite_football_live_comes_first() -> None:
    # The NFL team plays once a week, so its game beats the other favorites.
    assert shown(g("nhl", LIVE, fav=True), g("mlb", LIVE, Sport.MLB, fav=True),
                 g("nfl", LIVE, Sport.NFL, fav=True)) == ("nfl", Reason.FAVORITE_LIVE)


def test_favorite_hockey_live_beats_favorite_baseball_live() -> None:
    assert shown(g("mlb", LIVE, Sport.MLB, fav=True), g("nhl", LIVE, fav=True)) \
        == ("nhl", Reason.FAVORITE_LIVE)


def test_favorite_baseball_live_beats_any_hockey_live() -> None:
    assert shown(g("nhl", LIVE), g("mlb", LIVE, Sport.MLB, fav=True)) \
        == ("mlb", Reason.FAVORITE_LIVE)


def test_favorite_football_live_beats_any_hockey_live() -> None:
    assert shown(g("nhl", LIVE), g("nfl", LIVE, Sport.NFL, fav=True)) \
        == ("nfl", Reason.FAVORITE_LIVE)


def test_any_live_goes_hockey_then_football_then_baseball() -> None:
    nhl, nfl, mlb = g("nhl", LIVE), g("nfl", LIVE, Sport.NFL), g("mlb", LIVE, Sport.MLB)
    assert shown(mlb, nfl, nhl) == ("nhl", Reason.LIVE)
    assert shown(mlb, nfl) == ("nfl", Reason.LIVE)
    assert shown(mlb) == ("mlb", Reason.LIVE)


def test_breaks_and_delays_count_as_live() -> None:
    assert shown(g("later", SCHED, fav=True, start_h=2), g("now", GameStatus.BREAK)) \
        == ("now", Reason.LIVE)


def test_any_live_game_beats_a_favorites_final() -> None:
    assert shown(g("final", FINAL, fav=True, start_h=-3), g("live", LIVE, Sport.MLB)) \
        == ("live", Reason.LIVE)


def test_favorite_final_is_held_then_dropped() -> None:
    recent = g("recent", FINAL, Sport.NFL, fav=True, start_h=-4)
    old = g("old", FINAL, fav=True, start_h=-30)
    upcoming = g("soon", SCHED, Sport.MLB, start_h=1)
    assert shown(old, recent, upcoming) == ("recent", Reason.FAVORITE_RECENT_FINAL)
    assert shown(old, upcoming) == ("soon", Reason.UPCOMING)


def test_latest_favorite_final_first() -> None:
    assert shown(g("earlier", FINAL, fav=True, start_h=-5),
                 g("later", FINAL, Sport.MLB, fav=True, start_h=-3)) \
        == ("later", Reason.FAVORITE_RECENT_FINAL)


def test_favorite_next_game_is_the_soonest_in_any_sport() -> None:
    nhl = g("nhl", SCHED, fav=True, start_h=5)
    mlb = g("mlb", SCHED, Sport.MLB, fav=True, start_h=2)
    other = g("other", SCHED, start_h=1)
    assert shown(nhl, mlb, other) == ("mlb", Reason.FAVORITE_UPCOMING)


def test_any_next_game_when_no_favorite_plays() -> None:
    assert shown(g("nfl", SCHED, Sport.NFL, start_h=3), g("mlb", SCHED, Sport.MLB, start_h=1)) \
        == ("mlb", Reason.UPCOMING)
    # Same start time: hockey first.
    assert shown(g("mlb", SCHED, Sport.MLB, start_h=1), g("nhl", SCHED, start_h=1)) \
        == ("nhl", Reason.UPCOMING)


# -- staying put --------------------------------------------------------------------

def test_sticky_within_one_step() -> None:
    current = GameRef(sport=Sport.NHL, game_id="y")
    assert pick(g("x", LIVE), g("y", LIVE), current=current).ref == current


def test_an_earlier_step_takes_over_from_the_current_game() -> None:
    # Watching the favorite hockey team when the favorite football team kicks off.
    current = GameRef(sport=Sport.NHL, game_id="nhl")
    assert shown(g("nhl", LIVE, fav=True), g("nfl", LIVE, Sport.NFL, fav=True),
                 current=current) == ("nfl", Reason.FAVORITE_LIVE)


def test_nothing_to_show() -> None:
    assert pick() is None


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
