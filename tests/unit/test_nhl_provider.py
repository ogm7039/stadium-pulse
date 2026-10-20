"""NHL web API provider: parsers against saved real responses, HTTP against a
mock transport. No network."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest

from stadium_pulse.core.clock import ManualClock
from stadium_pulse.models import DataSource, Game, GameStatus
from stadium_pulse.providers.base import GameNotFoundError, ProviderDataError, ProviderUnavailableError
from stadium_pulse.providers.nhl import NhlWebProvider
from stadium_pulse.providers.nhl.parse import (
    map_status,
    parse_landing,
    parse_schedule,
    parse_situation,
    period_label,
)

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "nhl"
NOW = datetime(2026, 10, 19, 23, 0, tzinfo=UTC)


def load(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / name).read_text())


def landing(name: str) -> Game:
    return parse_landing(load(name), NOW)


# -- schedule ------------------------------------------------------------------

def test_schedule_covers_the_week() -> None:
    games = parse_schedule(load("schedule.json"), NOW)
    assert len(games) == 45
    assert all(g.source is DataSource.LIVE and g.scoring_plays is None for g in games)
    final = next(g for g in games if g.id == "2026020136")
    assert (final.status, final.away.abbreviation, final.away_score, final.home.abbreviation,
            final.home_score) == (GameStatus.FINAL, "CAR", 2, "CGY", 3)
    upcoming = next(g for g in games if g.id == "2026020137")
    assert upcoming.status is GameStatus.SCHEDULED
    assert upcoming.home_score is None and upcoming.away_score is None  # unknown, not 0
    assert upcoming.home.name == "New York Rangers" and upcoming.home.primary_color == "#0038A8"
    assert upcoming.scheduled_start == datetime(2026, 10, 19, 23, 0, tzinfo=UTC)


# -- landing ---------------------------------------------------------------------

def test_future_game_has_no_game_state() -> None:
    game = landing("landing_future.json")
    assert game.status is GameStatus.SCHEDULED and game.status_detail == "Scheduled"
    assert game.details is not None and game.details.period is None and game.details.clock is None


@pytest.mark.parametrize(("name", "detail", "period", "label", "score"), [
    ("landing_final.json", "Final", 3, "3rd", (2, 3)),
    ("landing_final_ot.json", "Final/OT", 4, "OT", (0, 1)),
    # The shootout winner's score already includes the shootout goal.
    ("landing_final_so.json", "Final/SO", 5, "SO", (3, 4)),
])
def test_finals(name: str, detail: str, period: int, label: str, score: tuple[int, int]) -> None:
    game = landing(name)
    d = game.details
    assert game.status is GameStatus.FINAL and game.status_detail == detail
    assert (d.period, d.period_label, d.clock_running) == (period, label, False)
    assert (game.away_score, game.home_score) == score
    assert d.home_skaters is None and d.away_empty_net is None


# Live landings recorded during real games on 19 Oct 2026 (ANA @ NYR, COL @ PHI,
# SJS @ TOR). The API only sends ``situation`` for special situations.

@pytest.mark.parametrize(("name", "skaters", "empty_nets"), [
    ("landing_live_home_pp.json", (4, 5), (False, False)),  # situationCode 1451
    ("landing_live_away_pp.json", (5, 4), (False, False)),  # 1541
    ("landing_live_4on4.json", (4, 4), (False, False)),  # 1441
    ("landing_live_empty_net.json", (6, 5), (True, False)),  # 0651, late 3rd (CRIT)
])
def test_live_strength(name: str, skaters: tuple[int, int], empty_nets: tuple[bool, bool]) -> None:
    game = landing(name)
    d = game.details
    assert game.status is GameStatus.IN_PROGRESS
    assert (d.away_skaters, d.home_skaters) == skaters
    assert (d.away_empty_net, d.home_empty_net) == empty_nets
    assert d.clock is not None and d.away_shots is not None and d.home_shots is not None


def test_live_power_play_details() -> None:
    game = landing("landing_live_home_pp.json")
    d = game.details
    assert (game.away.abbreviation, game.home.abbreviation) == ("ANA", "NYR")
    assert (game.status_detail, d.period_label, d.clock, d.clock_running) == \
        ("1st 17:19", "1st", "17:19", True)
    assert (d.away_shots, d.home_shots) == (2, 1)


def test_even_strength_has_no_situation_so_strength_stays_unknown() -> None:
    # No ``situation`` block at 5-on-5. Absence is not proof of 5-on-5 (3-on-3
    # overtime has none either), so strength is left unknown and nothing shows.
    game = landing("landing_live_even.json")
    d = game.details
    assert game.status is GameStatus.IN_PROGRESS and d.clock == "12:04"
    assert d.home_skaters is None and d.away_skaters is None and d.home_empty_net is None


def test_intermission_is_a_break_without_a_period_clock() -> None:
    game = landing("landing_live_intermission.json")
    d = game.details
    assert game.status is GameStatus.BREAK and game.status_detail == "1st intermission"
    # The raw timeRemaining ("08:55") counts down the intermission, not the period.
    assert load("landing_live_intermission.json")["clock"]["timeRemaining"] == "08:55"
    assert d.in_intermission is True and d.clock is None and d.home_skaters is None


# -- small pieces ------------------------------------------------------------------

@pytest.mark.parametrize(("code", "expected"), [
    ("1551", (5, 5, False, False)),
    ("1451", (4, 5, False, False)),  # home power play
    ("1541", (5, 4, False, False)),  # away power play
    ("0651", (6, 5, True, False)),  # away goalie pulled
    ("1560", (5, 6, False, True)),  # home goalie pulled (delayed penalty)
])
def test_situation_codes(code: str, expected: tuple[int, int, bool, bool]) -> None:
    s = parse_situation(code)
    assert (s["away_skaters"], s["home_skaters"], s["away_empty_net"], s["home_empty_net"]) == expected


@pytest.mark.parametrize("code", [None, "", "155", "15a1"])
def test_odd_situation_codes_are_unknown(code: str | None) -> None:
    assert parse_situation(code) == {}


@pytest.mark.parametrize(("number", "kind", "expected"), [
    (1, "REG", "1st"), (3, "REG", "3rd"), (4, "OT", "OT"), (5, "OT", "2OT"), (7, "OT", "4OT"),
    (5, "SO", "SO"), (2, "???", None),
])
def test_period_labels(number: int, kind: str, expected: str | None) -> None:
    assert period_label({"number": number, "periodType": kind, "maxRegulationPeriods": 3}) == expected


@pytest.mark.parametrize(("state", "schedule", "intermission", "expected"), [
    ("FUT", "OK", None, GameStatus.SCHEDULED),
    ("PRE", "OK", None, GameStatus.PREGAME),
    ("LIVE", "OK", False, GameStatus.IN_PROGRESS),
    ("CRIT", "OK", False, GameStatus.IN_PROGRESS),
    ("LIVE", "OK", True, GameStatus.BREAK),
    ("OFF", "OK", False, GameStatus.FINAL),
    ("FINAL", "OK", False, GameStatus.FINAL),
    ("FUT", "PPD", None, GameStatus.POSTPONED),
    ("LIVE", "SUSP", False, GameStatus.POSTPONED),
    ("FUT", "CNCL", None, GameStatus.CANCELLED),
    ("???", "OK", None, GameStatus.UNKNOWN),
])
def test_status_mapping(state: str, schedule: str, intermission: bool | None, expected: GameStatus) -> None:
    assert map_status(state, schedule, intermission) is expected


def test_malformed_payloads_are_data_errors() -> None:
    with pytest.raises(ProviderDataError):
        parse_landing({}, NOW)
    with pytest.raises(ProviderDataError):
        parse_schedule({"gameWeek": [{"games": [{"id": 1}]}]}, NOW)


# -- HTTP ----------------------------------------------------------------------------

def make_provider(handler: Any) -> NhlWebProvider:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return NhlWebProvider(ManualClock(NOW), client=client, base_url="https://nhl.test")


async def test_list_games_starts_the_week_yesterday() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/schedule/2026-10-18"
        return httpx.Response(200, json=load("schedule.json"))

    assert len(await make_provider(handler).list_games()) == 45


async def test_get_game_polls_the_landing() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/gamecenter/2026020136/landing"
        return httpx.Response(200, json=load("landing_final.json"))

    game = await make_provider(handler).get_game("2026020136")
    assert game.id == "2026020136" and game.fetched_at == NOW


async def test_errors() -> None:
    with pytest.raises(GameNotFoundError):
        await make_provider(lambda r: httpx.Response(200)).get_game("nhl-bos-tor")
    with pytest.raises(ProviderUnavailableError):
        await make_provider(lambda r: httpx.Response(502)).get_game("2026020136")
    with pytest.raises(GameNotFoundError):
        await make_provider(lambda r: httpx.Response(404)).get_game("2026020136")
