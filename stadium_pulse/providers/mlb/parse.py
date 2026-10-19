"""Pure parsers: MLB Stats API JSON -> normalized ``Game``.

Two payload shapes are understood, both requested with a ``fields`` filter
(see ``provider.py``):

* ``/v1/schedule?hydrate=linescore,team``: one entry per game, used for the
  catalog. Has scores and the linescore but no play list, so
  ``scoring_plays`` is ``None`` (unknown).
* ``/v1.1/game/{pk}/feed/live``: the full current state of one game,
  including the play list that confirms runs.

Field behaviour verified against real responses (Oct 2026 postseason; samples
in ``tests/fixtures/mlb/``):

* Between half-innings ``inningState`` is "Middle"/"End" while the status
  stays "In Progress"; balls/strikes still hold the last batter's final count,
  so they are reported as unknown there.
* A runner on base appears as ``linescore.offense.first`` etc.; an empty base
  is an absent key. Without an ``offense`` object, bases are unknown.
* Before the first pitch the linescore already reads "Top 1st, 0-0"; that is
  not game state, so upcoming games get empty details.
* A postponed game is listed twice in the schedule (original date with a
  ``rescheduleDate``, plus the new date) under the same ``gamePk``.
* Undecided postseason opponents are a placeholder team such as "TB/CLE".
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from pydantic import ValidationError

from stadium_pulse.models import (
    BaseballDetails,
    Bases,
    DataSource,
    Game,
    GameStatus,
    ScoreKind,
    ScoringPlay,
    Side,
    Sport,
    Team,
)
from stadium_pulse.providers.base import ProviderDataError
from stadium_pulse.providers.mlb.teams import TEAM_COLORS

JSON = Mapping[str, Any]

_BREAK_STATES = ("Middle", "End")
_NO_DETAILS = (GameStatus.SCHEDULED, GameStatus.PREGAME, GameStatus.POSTPONED,
               GameStatus.CANCELLED, GameStatus.UNKNOWN)


def parse_schedule(payload: JSON, fetched_at: datetime) -> list[Game]:
    """All games in a schedule response, one per ``gamePk``."""
    try:
        entries: dict[int, JSON] = {}
        for day in payload.get("dates", []):
            for entry in day["games"]:
                pk = entry["gamePk"]
                # The postponed original carries rescheduleDate; prefer the
                # rescheduled entry whichever order they arrive in.
                if pk not in entries or "rescheduleDate" in entries[pk]:
                    entries[pk] = entry
        return [_parse_schedule_entry(e, fetched_at) for e in entries.values()]
    except ProviderDataError:
        raise
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise ProviderDataError(f"mlb schedule: unexpected payload ({_brief(exc)})") from exc


def parse_feed(payload: JSON, fetched_at: datetime) -> Game:
    """One game from the live feed."""
    try:
        data, live = payload["gameData"], payload["liveData"]
        linescore = live.get("linescore") or {}
        plays = live.get("plays") or {}
        status, detail = _status(data["status"], linescore)
        details = _details(status, linescore)
        if status not in _NO_DETAILS:
            details = details.model_copy(update={"last_play": _last_play(plays)})
        return Game(
            id=str(payload["gamePk"]),
            sport=Sport.MLB,
            home=_team(data["teams"]["home"]),
            away=_team(data["teams"]["away"]),
            home_score=_runs(linescore, "home"),
            away_score=_runs(linescore, "away"),
            status=status,
            status_detail=detail,
            scheduled_start=_timestamp(data["datetime"]["dateTime"]),
            source=DataSource.LIVE,
            fetched_at=fetched_at,
            scoring_plays=_scoring_plays(payload["gamePk"], plays),
            details=details,
        )
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        # pydantic's ValidationError is a ValueError.
        raise ProviderDataError(f"mlb game feed: unexpected payload ({_brief(exc)})") from exc


# -- pieces ------------------------------------------------------------------

def _parse_schedule_entry(entry: JSON, fetched_at: datetime) -> Game:
    linescore = entry.get("linescore") or {}
    teams = entry["teams"]
    status, detail = _status(entry["status"], linescore)

    def score(side: str) -> int | None:
        runs = _runs(linescore, side)
        return runs if runs is not None else teams[side].get("score")

    return Game(
        id=str(entry["gamePk"]),
        sport=Sport.MLB,
        home=_team(teams["home"]["team"]),
        away=_team(teams["away"]["team"]),
        home_score=score("home"),
        away_score=score("away"),
        status=status,
        status_detail=detail,
        scheduled_start=_timestamp(entry["gameDate"]),
        source=DataSource.LIVE,
        fetched_at=fetched_at,
        scoring_plays=None,
        details=_details(status, linescore),
    )


def _team(raw: JSON) -> Team:
    team_id = raw["id"]
    abbreviation = raw.get("abbreviation") or ""
    if not 1 <= len(abbreviation) <= 4 or "/" in abbreviation:
        # Undecided postseason opponent ("TB/CLE"); the name keeps the detail.
        abbreviation = "TBD"
    primary, secondary = TEAM_COLORS.get(team_id, (None, None))
    return Team(
        id=str(team_id),
        abbreviation=abbreviation,
        name=raw.get("name") or abbreviation,
        primary_color=primary,
        secondary_color=secondary,
    )


def map_status(coded: str, code: str, inning_state: str | None) -> GameStatus:
    """Map MLB's codedGameState/statusCode (list: /api/v1/gameStatus)."""
    if coded == "S":
        return GameStatus.SCHEDULED
    if coded == "P":  # pre-game, warmup, delayed start: not under way yet
        return GameStatus.PREGAME
    if coded == "I":
        if code in ("I", "IH"):  # IH = instant replay
            return GameStatus.BREAK if inning_state in _BREAK_STATES else GameStatus.IN_PROGRESS
        return GameStatus.DELAYED  # "Delayed: Rain" etc.
    if coded in ("M", "N"):  # manager challenge / umpire review
        return GameStatus.IN_PROGRESS
    if coded in ("F", "O", "Q", "R"):  # final, game over, forfeits
        return GameStatus.FINAL
    if coded == "D":
        return GameStatus.POSTPONED
    if coded == "C":
        return GameStatus.CANCELLED
    if coded in ("T", "U"):
        # Suspended: it resumes on another day, which is closest to postponed.
        return GameStatus.POSTPONED
    return GameStatus.UNKNOWN


def _status(raw: JSON, linescore: JSON) -> tuple[GameStatus, str | None]:
    inning_state = linescore.get("inningState")
    status = map_status(raw.get("codedGameState", ""), raw.get("statusCode", ""), inning_state)
    detail = raw.get("detailedState")
    inning = linescore.get("currentInning")
    if status in (GameStatus.IN_PROGRESS, GameStatus.BREAK) and inning_state and inning:
        label = "Mid" if inning_state == "Middle" else inning_state
        detail = f"{label} {_ordinal(inning)}"
    return status, detail


def _details(status: GameStatus, linescore: JSON) -> BaseballDetails | None:
    if status in _NO_DETAILS:
        return BaseballDetails()
    inning_state = linescore.get("inningState")
    between = inning_state in _BREAK_STATES if inning_state else None
    half = (linescore.get("inningHalf") or "").lower()
    count_known = not between and status is not GameStatus.FINAL
    offense = linescore.get("offense")
    return BaseballDetails(
        inning=linescore.get("currentInning"),
        half=half if half in ("top", "bottom") else None,
        between_halves=between,
        balls=linescore.get("balls") if count_known else None,
        strikes=linescore.get("strikes") if count_known else None,
        outs=linescore.get("outs"),
        bases=Bases(first="first" in offense, second="second" in offense,
                    third="third" in offense) if isinstance(offense, Mapping) else None,
        batter=_name(offense, "batter"),
        pitcher=_name(linescore.get("defense"), "pitcher"),
    )


def _scoring_plays(game_pk: int, plays: JSON) -> tuple[ScoringPlay, ...] | None:
    """Completed scoring plays with the runs each one added.

    Runs per play = the batting side's score after it minus after the previous
    scoring play. An at-bat still in progress (a run scored on a wild pitch,
    say) is left out until it completes: its runs could still change, and the
    reconciler celebrates the score change as inferred in the meantime.
    """
    if "scoringPlays" not in plays:
        return None
    all_plays = plays["allPlays"]
    last = {Side.AWAY: 0, Side.HOME: 0}
    result: list[ScoringPlay] = []
    for index in sorted(plays["scoringPlays"]):
        play = all_plays[index]
        about, outcome = play["about"], play["result"]
        if not about.get("isComplete"):
            break
        side = Side.AWAY if about["isTopInning"] else Side.HOME
        after = {Side.AWAY: outcome["awayScore"], Side.HOME: outcome["homeScore"]}
        points = after[side] - last[side]
        last = after
        if points <= 0:
            continue
        result.append(ScoringPlay(
            id=f"{game_pk}-{about['atBatIndex']}",
            side=side,
            kind=ScoreKind.HOME_RUN if outcome.get("eventType") == "home_run" else ScoreKind.RUN,
            points=points,
            period=about.get("inning"),
            description=outcome.get("description"),
        ))
    return tuple(result)


def _last_play(plays: JSON) -> str | None:
    """Description of the most recent completed play."""
    for play in reversed(plays.get("allPlays") or []):
        if play.get("about", {}).get("isComplete"):
            return play.get("result", {}).get("description")
    return None


def _runs(linescore: JSON, side: str) -> int | None:
    return (linescore.get("teams") or {}).get(side, {}).get("runs")


def _name(section: Any, key: str) -> str | None:
    if not isinstance(section, Mapping):
        return None
    person = section.get(key)
    return person.get("fullName") if isinstance(person, Mapping) else None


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
