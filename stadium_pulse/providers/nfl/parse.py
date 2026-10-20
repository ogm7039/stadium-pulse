"""Pure parsers: ESPN site API NFL scoreboard JSON -> normalized ``Game``.

``/apis/site/v2/sports/football/nfl/scoreboard`` (optionally ``?dates=YYYYMMDD``)
lists events; each event carries status, scores, team colours and, while a
game is in progress, a ``competitions[0].situation`` block with down,
distance, possession and field position.

Score only: ``scoring_plays`` is ``None`` (owner's rule, see CLAUDE.md); the
football rules classify a jump of 6-8 points as a touchdown and 3 as a field
goal.

Field behaviour verified against real responses (Oct 2026; samples in
``tests/fixtures/nfl/``):

* Games that have not started report a score of "0"; that is not a real
  score, so it becomes unknown.
* Field position: ``possessionText`` reads "GB 42" (the GB 42-yard line) and
  is converted to yards from the home goal line, checked against finished
  games' plays. (Their ``start.yardLine`` is measured from the home goal line
  too, but ``situation.yardLine`` is not yet confirmed, so it is not used.)
* Finals in overtime keep ``STATUS_FINAL`` with the detail "Final/OT".
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from pydantic import ValidationError

from stadium_pulse.models import DataSource, FootballDetails, Game, GameStatus, Side, Sport, Team
from stadium_pulse.providers.base import ProviderDataError

JSON = Mapping[str, Any]

_POSITION = re.compile(r"^(?:([A-Z]{2,4}) )?(\d{1,2})$")
_HEX = re.compile(r"^[0-9a-fA-F]{6}$")


def parse_scoreboard(payload: JSON, fetched_at: datetime) -> list[Game]:
    try:
        return [_parse_event(e, fetched_at) for e in payload.get("events", [])]
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise ProviderDataError(f"nfl scoreboard: unexpected payload ({_brief(exc)})") from exc


def find_event(payload: JSON, game_id: str, fetched_at: datetime) -> Game | None:
    for event in payload.get("events", []):
        if str(event.get("id")) == game_id:
            try:
                return _parse_event(event, fetched_at)
            except (KeyError, TypeError, ValueError, IndexError) as exc:
                raise ProviderDataError(f"nfl game: unexpected payload ({_brief(exc)})") from exc
    return None


def map_status(state: str | None, name: str | None) -> GameStatus:
    """ESPN status ``type.state`` (pre/in/post) refined by ``type.name``."""
    name = name or ""
    if name == "STATUS_POSTPONED" or name == "STATUS_SUSPENDED":
        return GameStatus.POSTPONED
    if name in ("STATUS_CANCELED", "STATUS_CANCELLED"):
        return GameStatus.CANCELLED
    if state == "pre":
        return GameStatus.SCHEDULED
    if state == "in":
        if name in ("STATUS_HALFTIME", "STATUS_END_PERIOD"):
            return GameStatus.BREAK
        if "DELAY" in name:
            return GameStatus.DELAYED
        return GameStatus.IN_PROGRESS
    if state == "post":
        return GameStatus.FINAL
    return GameStatus.UNKNOWN


def yards_from_home_goal(text: str | None, home: Team, away: Team) -> float | None:
    """"GB 42" -> 42 if GB is home, 58 if away; "50" -> midfield."""
    match = _POSITION.match((text or "").strip())
    if not match:
        return None
    side, yards = match.group(1), int(match.group(2))
    if yards > 50:
        return None
    if side is None:
        return 50.0 if yards == 50 else None
    if side == home.abbreviation:
        return float(yards)
    if side == away.abbreviation:
        return float(100 - yards)
    return None


# -- pieces ------------------------------------------------------------------

def _parse_event(event: JSON, fetched_at: datetime) -> Game:
    competition = event["competitions"][0]
    by_side = {c["homeAway"]: c for c in competition["competitors"]}
    home, away = _team(by_side["home"]["team"]), _team(by_side["away"]["team"])
    status_raw = event.get("status") or competition.get("status") or {}
    kind = status_raw.get("type") or {}
    status = map_status(kind.get("state"), kind.get("name"))
    started = status not in (GameStatus.SCHEDULED, GameStatus.POSTPONED,
                             GameStatus.CANCELLED, GameStatus.UNKNOWN)

    def score(side: str) -> int | None:
        value = by_side[side].get("score")
        return int(value) if started and value not in (None, "") else None

    return Game(
        id=str(event["id"]),
        sport=Sport.NFL,
        home=home,
        away=away,
        home_score=score("home"),
        away_score=score("away"),
        status=status,
        status_detail=kind.get("shortDetail") or kind.get("detail"),
        scheduled_start=_timestamp(event["date"]),
        source=DataSource.LIVE,
        fetched_at=fetched_at,
        scoring_plays=None,
        details=_details(status, status_raw, competition, home, away, by_side) if started
        else FootballDetails(),
    )


def _team(raw: JSON) -> Team:
    abbreviation = raw["abbreviation"]
    return Team(
        id=str(raw["id"]),
        abbreviation=abbreviation,
        name=raw.get("displayName") or abbreviation,
        primary_color=_color(raw.get("color")),
        secondary_color=_color(raw.get("alternateColor")),
    )


def _details(status: GameStatus, status_raw: JSON, competition: JSON, home: Team, away: Team,
             by_side: Mapping[str, JSON]) -> FootballDetails:
    final = status is GameStatus.FINAL
    period = status_raw.get("period")
    halftime = (status_raw.get("type") or {}).get("name") == "STATUS_HALFTIME"
    # At a final, and at halftime (where ESPN leaves the last down behind), the
    # situation block is stale.
    situation = {} if final or halftime else competition.get("situation") or {}
    if not situation:
        # No situation block: field state is unknown, not "no possession".
        return FootballDetails(
            quarter=period if isinstance(period, int) and period >= 1 else None,
            clock=None if final else status_raw.get("displayClock"),
            in_halftime=False if final else halftime,
        )

    team_side = {by_side["home"]["team"]["id"]: Side.HOME, by_side["away"]["team"]["id"]: Side.AWAY}
    possession = team_side.get(situation.get("possession"))
    down = situation.get("down")
    down = down if isinstance(down, int) and 1 <= down <= 4 else None
    ball = yards_from_home_goal(situation.get("possessionText"), home, away)
    short_text = situation.get("shortDownDistanceText")
    last_play = situation.get("lastPlay")
    return FootballDetails(
        quarter=period if isinstance(period, int) and period >= 1 else None,
        clock=status_raw.get("displayClock"),
        possession=possession.value if possession else None,
        down=down,
        yards_to_go=situation.get("distance") if down is not None else None,
        goal_to_go=("Goal" in short_text) if down is not None and short_text else None,
        ball_yards_from_home_goal=ball,
        # ESPN flags kickoffs and tries (down -1) as red zone; only trust it on a real down.
        red_zone=situation.get("isRedZone") if down is not None else None,
        in_halftime=halftime,
        last_play=last_play.get("text") if isinstance(last_play, Mapping) else None,
    )


def _color(value: Any) -> str | None:
    return f"#{value.upper()}" if isinstance(value, str) and _HEX.match(value) else None


def _timestamp(value: str) -> datetime:
    # ESPN writes "2026-10-20T00:15Z" (no seconds); fromisoformat accepts it.
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError(f"timestamp without timezone: {value!r}")
    return parsed


def _brief(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        first = exc.errors()[0]
        return f"{'.'.join(map(str, first['loc']))}: {first['msg']}"
    return repr(exc)
