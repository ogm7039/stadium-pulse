"""Pure parsers: NHL web API (api-web.nhle.com) JSON -> normalized ``Game``.

* ``/v1/schedule/{date}``: a week of games starting at ``date``, with scores
  and the period for started games. Used for the catalog.
* ``/v1/gamecenter/{id}/landing``: one game's current state (~10 KB), polled
  for the game on screen.

Score only: ``scoring_plays`` is ``None``. Per the owner's rule the lights fire
when the score goes up and a called-back goal silently lowers it again, so no
play list is needed (see CLAUDE.md).

Field behaviour verified against real responses (Oct 2026; samples in
``tests/fixtures/nhl/``):

* ``gameState``: FUT, PRE, LIVE, CRIT (late in a close game), OFF, FINAL.
  ``gameScheduleState`` OK/PPD/SUSP/CNCL overrides it.
* ``situationCode`` is 4 digits: away goalie in net (1/0), away skaters, home
  skaters, home goalie in net. "1451" = home power play; "0651" = away net
  empty with 6 skaters. Checked against goals the API marks "pp".
* A shootout winner's score already includes the shootout goal.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from pydantic import ValidationError

from stadium_pulse.models import DataSource, Game, GameStatus, HockeyDetails, Sport, Team
from stadium_pulse.providers.base import ProviderDataError
from stadium_pulse.providers.nhl.teams import TEAM_COLORS

JSON = Mapping[str, Any]

_UPCOMING = (GameStatus.SCHEDULED, GameStatus.PREGAME, GameStatus.POSTPONED,
             GameStatus.CANCELLED, GameStatus.UNKNOWN)


def parse_schedule(payload: JSON, fetched_at: datetime) -> list[Game]:
    try:
        return [_parse_game(g, fetched_at)
                for day in payload.get("gameWeek", []) for g in day["games"]]
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise ProviderDataError(f"nhl schedule: unexpected payload ({_brief(exc)})") from exc


def parse_landing(payload: JSON, fetched_at: datetime) -> Game:
    try:
        return _parse_game(payload, fetched_at)
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise ProviderDataError(f"nhl game: unexpected payload ({_brief(exc)})") from exc


def map_status(game_state: str, schedule_state: str | None, in_intermission: bool | None) -> GameStatus:
    if schedule_state in ("PPD", "SUSP"):  # suspended games resume another day
        return GameStatus.POSTPONED
    if schedule_state == "CNCL":
        return GameStatus.CANCELLED
    if game_state == "FUT":
        return GameStatus.SCHEDULED
    if game_state == "PRE":
        return GameStatus.PREGAME
    if game_state in ("LIVE", "CRIT"):
        return GameStatus.BREAK if in_intermission else GameStatus.IN_PROGRESS
    if game_state in ("OFF", "FINAL"):
        return GameStatus.FINAL
    return GameStatus.UNKNOWN


def period_label(descriptor: JSON | None) -> str | None:
    """"1st".."3rd", "OT" (playoffs: "2OT", "3OT"...), "SO"."""
    if not descriptor:
        return None
    number, kind = descriptor.get("number"), descriptor.get("periodType")
    regulation = descriptor.get("maxRegulationPeriods") or 3
    if kind == "SO":
        return "SO"
    if kind == "OT" and isinstance(number, int):
        extra = number - regulation
        return "OT" if extra <= 1 else f"{extra}OT"
    if kind == "REG" and isinstance(number, int):
        return _ordinal(number)
    return None


def parse_situation(code: str | None) -> dict[str, Any]:
    """Skaters and empty nets from a 4-digit situationCode; unknown if absent/odd."""
    if not code or len(code) != 4 or not code.isdigit():
        return {}
    away_goalie, away_skaters, home_skaters, home_goalie = (int(c) for c in code)
    return {
        "away_skaters": away_skaters,
        "home_skaters": home_skaters,
        "away_empty_net": away_goalie == 0,
        "home_empty_net": home_goalie == 0,
    }


# -- pieces ------------------------------------------------------------------

def _parse_game(raw: JSON, fetched_at: datetime) -> Game:
    clock = raw.get("clock") or {}
    descriptor = raw.get("periodDescriptor")
    status = map_status(raw["gameState"], raw.get("gameScheduleState"), clock.get("inIntermission"))
    label = period_label(descriptor)
    details = _details(status, raw, clock, label)
    return Game(
        id=str(raw["id"]),
        sport=Sport.NHL,
        home=_team(raw["homeTeam"]),
        away=_team(raw["awayTeam"]),
        home_score=raw["homeTeam"].get("score"),
        away_score=raw["awayTeam"].get("score"),
        status=status,
        status_detail=_status_detail(status, label, details),
        scheduled_start=_timestamp(raw["startTimeUTC"]),
        source=DataSource.LIVE,
        fetched_at=fetched_at,
        scoring_plays=None,
        details=details,
    )


def _team(raw: JSON) -> Team:
    abbreviation = raw["abbrev"]
    common = _text(raw.get("commonName")) or _text(raw.get("name"))
    place = _text(raw.get("placeName"))
    primary, secondary = TEAM_COLORS.get(raw["id"], (None, None))
    return Team(
        id=str(raw["id"]),
        abbreviation=abbreviation,
        name=f"{place} {common}" if place and common else common or abbreviation,
        primary_color=primary,
        secondary_color=secondary,
    )


def _details(status: GameStatus, raw: JSON, clock: JSON, label: str | None) -> HockeyDetails:
    if status in _UPCOMING:
        return HockeyDetails()
    descriptor = raw.get("periodDescriptor") or {}
    final = status is GameStatus.FINAL
    in_intermission = clock.get("inIntermission")
    situation = raw.get("situation") or {}
    # Strength only matters while play is on; at a final it is stale.
    strength = {} if final or in_intermission else parse_situation(situation.get("situationCode"))
    return HockeyDetails(
        home_shots=raw["homeTeam"].get("sog"),
        away_shots=raw["awayTeam"].get("sog"),
        period=descriptor.get("number"),
        period_label=label,
        # During an intermission timeRemaining counts the intermission, not the period.
        clock=None if final or in_intermission else clock.get("timeRemaining"),
        clock_running=False if final else clock.get("running"),
        in_intermission=False if final else in_intermission,
        **strength,
    )


def _status_detail(status: GameStatus, label: str | None, d: HockeyDetails) -> str | None:
    if status is GameStatus.SCHEDULED:
        return "Scheduled"
    if status is GameStatus.PREGAME:
        return "Pregame"
    if status is GameStatus.POSTPONED:
        return "Postponed"
    if status is GameStatus.CANCELLED:
        return "Cancelled"
    if status is GameStatus.FINAL:
        return "Final" if label in (None, "1st", "2nd", "3rd") else f"Final/{label}"
    if status is GameStatus.BREAK:
        return f"{label} intermission" if label else "Intermission"
    if status is GameStatus.IN_PROGRESS:
        return " ".join(x for x in (label, d.clock) if x) or None
    return None


def _text(value: Any) -> str | None:
    """The API's localized strings look like {"default": "Rangers", "fr": ...}."""
    if isinstance(value, Mapping):
        return value.get("default")
    return value if isinstance(value, str) else None


def _timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError(f"timestamp without timezone: {value!r}")
    return parsed


def _ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _brief(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        first = exc.errors()[0]
        return f"{'.'.join(map(str, first['loc']))}: {first['msg']}"
    return repr(exc)
