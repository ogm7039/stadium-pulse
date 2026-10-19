"""MLB Stats API provider: parsers against saved real responses, HTTP handling
against a mock transport. No network."""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest

from stadium_pulse.core.clock import ManualClock
from stadium_pulse.core.scoring import ScoringReconciler
from stadium_pulse.models import DataSource, Game, GameStatus, ScoreKind, Side
from stadium_pulse.providers.base import (
    GameNotFoundError,
    ProviderDataError,
    ProviderUnavailableError,
)
from stadium_pulse.providers.mlb import MlbStatsProvider
from stadium_pulse.providers.mlb.parse import map_status, parse_feed, parse_schedule
from stadium_pulse.providers.mlb.provider import FEED_FIELDS, SCHEDULE_FIELDS

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "mlb"
NOW = datetime(2026, 10, 19, 23, 0, tzinfo=UTC)


def load(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / name).read_text())


def feed(name: str) -> Game:
    return parse_feed(load(name), NOW)


def runs_by_side(game: Game) -> dict[Side, int]:
    return {s: sum(p.points for p in game.scoring_plays or () if p.side is s) for s in Side}


# -- schedule ------------------------------------------------------------------

def test_schedule_lists_each_game_once() -> None:
    games = parse_schedule(load("schedule.json"), NOW)
    ids = [g.id for g in games]
    assert len(ids) == len(set(ids)) == 13
    assert all(g.source is DataSource.LIVE and g.scoring_plays is None for g in games)


def test_postponed_game_keeps_the_rescheduled_entry() -> None:
    game = next(g for g in parse_schedule(load("schedule.json"), NOW) if g.id == "849817")
    assert game.status is GameStatus.FINAL
    assert game.scheduled_start == datetime(2026, 10, 18, 21, 8, tzinfo=UTC)
    assert (game.away.abbreviation, game.away_score, game.home.abbreviation, game.home_score) == \
        ("TB", 3, "CLE", 1)


def test_schedule_upcoming_and_placeholder_teams() -> None:
    games = {g.id: g for g in parse_schedule(load("schedule.json"), NOW)}
    alcs6 = games["849815"]
    assert alcs6.status is GameStatus.SCHEDULED
    assert alcs6.home_score is None and alcs6.away_score is None  # unknown, not 0
    assert alcs6.home.primary_color == "#092C5C"  # colours come from the static table
    world_series = games["849805"]
    assert world_series.away.abbreviation == "TBD"
    assert world_series.away.name == "TB/CLE"
    assert world_series.away.primary_color is None


# -- live feed -------------------------------------------------------------------

def test_pregame_has_no_game_state() -> None:
    game = feed("feed_pregame.json")
    assert game.status is GameStatus.PREGAME
    # The feed already says "Top 1st" before the first pitch; that is not real.
    assert game.details is not None and game.details.inning is None
    assert game.details.bases is None and game.details.outs is None
    assert game.scoring_plays == ()


def test_bases_loaded_mid_at_bat() -> None:
    game = feed("feed_bases_loaded.json")
    d = game.details
    assert game.status is GameStatus.IN_PROGRESS and game.status_detail == "Top 1st"
    assert (d.inning, d.half, d.between_halves) == (1, "top", False)
    assert (d.balls, d.strikes, d.outs) == (2, 2, 2)
    assert d.bases is not None and (d.bases.first, d.bases.second, d.bases.third) == (True, True, True)
    assert d.batter == "Chandler Simpson" and d.pitcher == "Parker Messick"
    assert game.scoring_plays == ()


def test_first_run_is_a_confirmed_play() -> None:
    game = feed("feed_first_run.json")
    assert (game.away_score, game.home_score) == (1, 0)
    [play] = game.scoring_plays
    assert (play.id, play.side, play.kind, play.points, play.period) == \
        ("849817-5", Side.AWAY, ScoreKind.RUN, 1, 1)
    assert "Yandy Díaz scores" in play.description


@pytest.mark.parametrize(("name", "detail", "half"), [
    ("feed_end_3rd.json", "End 3rd", "bottom"),
    ("feed_mid_5th.json", "Mid 5th", "top"),
])
def test_between_halves_is_a_break_without_a_count(name: str, detail: str, half: str) -> None:
    game = feed(name)
    d = game.details
    assert game.status is GameStatus.BREAK and game.status_detail == detail
    assert d.between_halves is True and d.half == half and d.outs == 3
    # The feed still holds the previous batter's final count; don't show it.
    assert d.balls is None and d.strikes is None


@pytest.mark.parametrize("name", ["feed_final.json", "feed_home_runs_final.json"])
def test_final_scoring_plays_add_up_to_the_score(name: str) -> None:
    game = feed(name)
    assert game.status is GameStatus.FINAL
    assert runs_by_side(game) == {Side.AWAY: game.away_score, Side.HOME: game.home_score}


def test_multi_run_home_run() -> None:
    plays = {p.id: p for p in feed("feed_home_runs_final.json").scoring_plays}
    homer = plays["849810-15"]
    assert (homer.side, homer.kind, homer.points, homer.period) == (Side.HOME, ScoreKind.HOME_RUN, 3, 2)
    assert plays["849810-26"].kind is ScoreKind.RUN and plays["849810-26"].points == 2


def test_incomplete_scoring_at_bat_is_not_confirmed_yet() -> None:
    payload = copy.deepcopy(load("feed_first_run.json"))
    plays = payload["liveData"]["plays"]
    plays["allPlays"][plays["scoringPlays"][0]]["about"]["isComplete"] = False
    assert parse_feed(payload, NOW).scoring_plays == ()


def test_reconciler_celebrates_the_real_run_once() -> None:
    reconciler = ScoringReconciler(feed("feed_bases_loaded.json"))
    [attribution] = reconciler.update(feed("feed_first_run.json"))
    assert attribution.confirmed and attribution.side is Side.AWAY and attribution.points == 1
    assert reconciler.update(feed("feed_first_run.json")) == []


@pytest.mark.parametrize(("coded", "code", "inning_state", "expected"), [
    ("S", "S", None, GameStatus.SCHEDULED),
    ("P", "P", None, GameStatus.PREGAME),
    ("P", "PW", None, GameStatus.PREGAME),  # warmup
    ("P", "PR", None, GameStatus.PREGAME),  # delayed start: rain
    ("I", "I", "Top", GameStatus.IN_PROGRESS),
    ("I", "I", "Middle", GameStatus.BREAK),
    ("I", "I", "End", GameStatus.BREAK),
    ("I", "IH", "Bottom", GameStatus.IN_PROGRESS),  # instant replay
    ("I", "IR", "Top", GameStatus.DELAYED),  # rain delay
    ("M", "MA", "Top", GameStatus.IN_PROGRESS),  # manager challenge
    ("N", "NH", "Top", GameStatus.IN_PROGRESS),  # umpire review
    ("F", "F", None, GameStatus.FINAL),
    ("O", "O", None, GameStatus.FINAL),  # game over
    ("F", "FR", None, GameStatus.FINAL),  # completed early: rain
    ("Q", "Q", None, GameStatus.FINAL),  # forfeit
    ("D", "DR", None, GameStatus.POSTPONED),
    ("C", "CR", None, GameStatus.CANCELLED),
    ("U", "UR", None, GameStatus.POSTPONED),  # suspended
    ("X", "X", None, GameStatus.UNKNOWN),
])
def test_status_mapping(coded: str, code: str, inning_state: str | None, expected: GameStatus) -> None:
    assert map_status(coded, code, inning_state) is expected


def test_malformed_payloads_are_data_errors() -> None:
    with pytest.raises(ProviderDataError):
        parse_feed({}, NOW)
    with pytest.raises(ProviderDataError):
        parse_schedule({"dates": [{"games": [{"gamePk": 1}]}]}, NOW)
    bad_count = copy.deepcopy(load("feed_bases_loaded.json"))
    bad_count["liveData"]["linescore"]["strikes"] = 7
    with pytest.raises(ProviderDataError, match="strikes"):
        parse_feed(bad_count, NOW)


# -- HTTP ---------------------------------------------------------------------------

Handler = Callable[[httpx.Request], httpx.Response]


def make_provider(handler: Handler) -> MlbStatsProvider:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return MlbStatsProvider(ManualClock(NOW), client=client, base_url="https://mlb.test/api")


async def test_list_games_requests_a_window_around_today() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=load("schedule.json"))

    games = await make_provider(handler).list_games()
    assert len(games) == 13
    [request] = seen
    assert request.url.path == "/api/v1/schedule"
    params = request.url.params
    assert (params["sportId"], params["startDate"], params["endDate"]) == ("1", "2026-10-18", "2026-10-26")
    assert params["hydrate"] == "linescore,team" and params["fields"] == SCHEDULE_FIELDS


async def test_get_game_uses_the_filtered_live_feed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1.1/game/849817/feed/live"
        assert request.url.params["fields"] == FEED_FIELDS
        return httpx.Response(200, json=load("feed_final.json"))

    game = await make_provider(handler).get_game("849817")
    assert game.id == "849817" and game.fetched_at == NOW


async def test_non_numeric_id_is_not_requested() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no request expected")

    with pytest.raises(GameNotFoundError):
        await make_provider(handler).get_game("mlb-nyy-bos")


def _raise(exc: Exception) -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        raise exc
    return handler


@pytest.mark.parametrize(("handler", "error"), [
    (lambda r: httpx.Response(503), ProviderUnavailableError),
    (lambda r: httpx.Response(429), ProviderUnavailableError),
    (lambda r: httpx.Response(404), GameNotFoundError),
    (lambda r: httpx.Response(400), ProviderDataError),
    (lambda r: httpx.Response(200, text="<html>maintenance</html>"), ProviderDataError),
    (lambda r: httpx.Response(200, json={"gamePk": 1}), ProviderDataError),
    (_raise(httpx.ConnectError("no route")), ProviderUnavailableError),
    (_raise(httpx.ReadTimeout("slow")), ProviderUnavailableError),
])
async def test_http_failures_map_to_provider_errors(handler: Handler, error: type[Exception]) -> None:
    with pytest.raises(error):
        await make_provider(handler).get_game("849817")
