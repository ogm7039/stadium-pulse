"""ESPN NFL provider: parsers against saved real responses, HTTP against a mock
transport. No network."""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest

from stadium_pulse.core.clock import ManualClock
from stadium_pulse.models import DataSource, GameStatus, Team
from stadium_pulse.providers.base import GameNotFoundError, ProviderDataError
from stadium_pulse.providers.nfl import EspnNflProvider
from stadium_pulse.providers.nfl.parse import (
    find_event,
    map_status,
    parse_scoreboard,
    yards_from_home_goal,
)

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "nfl"
NOW = datetime(2026, 10, 19, 23, 0, tzinfo=UTC)
MNF = "401873008"  # WSH @ SF, Monday 19 Oct 2026, 8:15 PM EDT (00:15 UTC Tuesday)


def load(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / name).read_text())


def test_week_scoreboard() -> None:
    games = {g.id: g for g in parse_scoreboard(load("scoreboard_week.json"), NOW)}
    assert len(games) == 14
    assert all(g.source is DataSource.LIVE and g.scoring_plays is None for g in games.values())
    gb = games["401873007"]
    assert (gb.status, gb.status_detail, gb.away.abbreviation, gb.away_score, gb.home.name,
            gb.home_score) == (GameStatus.FINAL, "Final", "DAL", 13, "Green Bay Packers", 23)
    assert gb.details.quarter == 4 and gb.details.possession is None
    ot = games["401872995"]
    assert ot.status_detail == "Final/OT" and ot.details.quarter == 5


def test_unstarted_game_scores_are_unknown_not_zero() -> None:
    game = next(g for g in parse_scoreboard(load("scoreboard_week.json"), NOW) if g.id == MNF)
    assert game.status is GameStatus.SCHEDULED
    assert game.home_score is None and game.away_score is None  # ESPN sends "0"
    assert game.details.quarter is None
    assert game.scheduled_start == datetime(2026, 10, 20, 0, 15, tzinfo=UTC)


def test_team_colours_come_from_espn() -> None:
    game = find_event(load("scoreboard_week.json"), "401873007", NOW)
    assert game is not None
    assert game.home.primary_color == "#204E32" and game.home.secondary_color == "#FFB612"


# Live scoreboards recorded during Monday Night Football, 19 Oct 2026
# (WSH @ SF; ESPN team ids 28 = WSH away, 25 = SF home).

def live(name: str) -> Any:
    game = find_event(load(name), MNF, NOW)
    assert game is not None
    return game


def test_live_drive() -> None:
    game = live("scoreboard_live_drive.json")
    d = game.details
    assert game.status is GameStatus.IN_PROGRESS and (game.away_score, game.home_score) == (3, 13)
    assert (d.quarter, d.clock, d.possession, d.down, d.yards_to_go, d.goal_to_go) == \
        (2, "11:03", "home", 1, 10, False)
    # "WSH 44": the WSH (away) 44-yard line = 56 yards from the SF (home) goal line.
    # ESPN's own situation.yardLine agrees (same home-goal-line convention).
    assert d.ball_yards_from_home_goal == 56.0
    raw = load("scoreboard_live_drive.json")["events"][0]["competitions"][0]["situation"]
    assert raw["yardLine"] == 56 and d.red_zone is False and d.last_play


def test_live_midfield() -> None:
    d = live("scoreboard_live_midfield.json").details
    assert (d.possession, d.down, d.yards_to_go, d.ball_yards_from_home_goal) == ("away", 2, 1, 50.0)


def test_kickoff_has_no_down_and_no_red_zone() -> None:
    # During kickoffs/tries ESPN sends down -1, no possession or spot text, and
    # isRedZone true; none of that is a real field state.
    raw = load("scoreboard_live_kickoff.json")["events"][0]["competitions"][0]["situation"]
    assert (raw["down"], raw["isRedZone"]) == (-1, True)
    d = live("scoreboard_live_kickoff.json").details
    assert d.down is None and d.yards_to_go is None and d.possession is None
    assert d.ball_yards_from_home_goal is None and d.red_zone is None


def test_halftime_drops_the_stale_situation() -> None:
    game = live("scoreboard_live_halftime.json")
    d = game.details
    assert game.status is GameStatus.BREAK and game.status_detail == "Halftime"
    assert d.in_halftime is True
    # ESPN leaves "1st & 11" behind at halftime; it is not shown or used.
    assert d.down is None and d.possession is None and d.ball_yards_from_home_goal is None


def test_goal_to_go_text() -> None:
    # Not seen live yet: the recorded drive with ESPN's goal-to-go wording swapped in.
    payload = copy.deepcopy(load("scoreboard_live_drive.json"))
    situation = payload["events"][0]["competitions"][0]["situation"]
    situation.update({"down": 1, "distance": 4, "possessionText": "WSH 4",
                      "shortDownDistanceText": "1st & Goal", "isRedZone": True})
    d = find_event(payload, MNF, NOW).details
    assert d.goal_to_go is True and d.red_zone is True and d.ball_yards_from_home_goal == 96.0


GB = Team(id="9", abbreviation="GB", name="Green Bay Packers")
DAL = Team(id="6", abbreviation="DAL", name="Dallas Cowboys")


@pytest.mark.parametrize(("text", "expected"), [
    ("GB 10", 10.0), ("GB 50", 50.0), ("DAL 34", 66.0), ("DAL 1", 99.0), ("50", 50.0),
    ("KC 20", None), ("GB 51", None), ("", None), (None, None), ("40", None),
])
def test_field_position(text: str | None, expected: float | None) -> None:
    # Checked against real plays: GB 10 -> yardLine 10, DAL 34 -> 66 (home GB).
    assert yards_from_home_goal(text, GB, DAL) == expected


@pytest.mark.parametrize(("state", "name", "expected"), [
    ("pre", "STATUS_SCHEDULED", GameStatus.SCHEDULED),
    ("in", "STATUS_IN_PROGRESS", GameStatus.IN_PROGRESS),
    ("in", "STATUS_HALFTIME", GameStatus.BREAK),
    ("in", "STATUS_END_PERIOD", GameStatus.BREAK),
    ("in", "STATUS_DELAYED", GameStatus.DELAYED),
    ("in", "STATUS_RAIN_DELAY", GameStatus.DELAYED),
    ("post", "STATUS_FINAL", GameStatus.FINAL),
    ("post", "STATUS_POSTPONED", GameStatus.POSTPONED),
    ("pre", "STATUS_POSTPONED", GameStatus.POSTPONED),
    ("post", "STATUS_CANCELED", GameStatus.CANCELLED),
    ("in", "STATUS_SUSPENDED", GameStatus.POSTPONED),
    ("???", "STATUS_WHO_KNOWS", GameStatus.UNKNOWN),
])
def test_status_mapping(state: str, name: str, expected: GameStatus) -> None:
    assert map_status(state, name) is expected


def test_malformed_payloads_are_data_errors() -> None:
    with pytest.raises(ProviderDataError):
        parse_scoreboard({"events": [{"id": "1"}]}, NOW)
    with pytest.raises(ProviderDataError):
        find_event({"events": [{"id": "1", "competitions": []}]}, "1", NOW)


# -- HTTP ----------------------------------------------------------------------------

async def test_get_game_polls_that_days_scoreboard() -> None:
    seen: list[httpx.URL] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url)
        name = "scoreboard_sunday.json" if "dates" in request.url.params else "scoreboard_week.json"
        return httpx.Response(200, json=load(name))

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = EspnNflProvider(ManualClock(NOW), client=client, base_url="https://espn.test/nfl")
    assert len(await provider.list_games()) == 14
    game = await provider.get_game("401873007")  # Sunday night, 00:20 UTC Monday
    assert game.home.abbreviation == "GB"
    assert seen[-1].path == "/nfl/scoreboard" and seen[-1].params["dates"] == "20261018"


async def test_get_game_learns_unknown_dates_and_rejects_strangers() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "dates" in request.url.params:
            assert request.url.params["dates"] == "20261019"  # Monday night is Monday's game
        return httpx.Response(200, json=load("scoreboard_week.json"))

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = EspnNflProvider(ManualClock(NOW), client=client, base_url="https://espn.test/nfl")
    assert (await provider.get_game(MNF)).id == MNF  # fetches the week first
    with pytest.raises(GameNotFoundError):
        await provider.get_game("999")
    with pytest.raises(GameNotFoundError):
        await provider.get_game("nfl-kc-den")
