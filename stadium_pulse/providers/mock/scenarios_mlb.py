"""Scripted MLB games. Each factory receives the provider's start time."""

from __future__ import annotations

from datetime import datetime, timedelta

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
)
from stadium_pulse.providers.mock.teams import MLB_TEAMS
from stadium_pulse.providers.mock.timeline import Timeline

LIVE = GameStatus.IN_PROGRESS
EMPTY = {"first": False, "second": False, "third": False}


def _game(game_id: str, away: str, home: str, start: datetime, **kw: object) -> Game:
    return Game.model_validate(
        {
            "id": game_id,
            "sport": Sport.MLB,
            "home": MLB_TEAMS[home],
            "away": MLB_TEAMS[away],
            "scheduled_start": start,
            "source": DataSource.SIMULATED,
            "fetched_at": start,
            "scoring_plays": (),
            "details": BaseballDetails(),
            **kw,
        }
    )


def _runs(gid: str, n: int, side: Side, kind: ScoreKind, runs: int, inning: int, text: str) -> ScoringPlay:
    return ScoringPlay(id=f"{gid}-play-{n}", side=side, kind=kind, points=runs, period=inning,
                       description=text)


def _pa(balls: int = 0, strikes: int = 0, outs: int | None = None, **bases: bool) -> dict[str, object]:
    """Plate-appearance state helper; bases given are merged over 'empty'."""
    data: dict[str, object] = {"balls": balls, "strikes": strikes, "bases": {**EMPTY, **bases}}
    if outs is not None:
        data["outs"] = outs
    return data


def nyy_at_bos(base: datetime) -> list[Game]:
    """Runners reach/advance/steal, sac fly, missing base data, HR, inning changes, final."""
    gid = "mlb-nyy-bos"
    a, h = Side.AWAY, Side.HOME
    tl = Timeline(_game(gid, "NYY", "BOS", base + timedelta(minutes=5), status=GameStatus.PREGAME,
                        status_detail="Pregame", home_score=0, away_score=0))
    top1 = {"inning": 1, "half": "top", "between_halves": False}
    tl.step("Top 1st", status=LIVE, details={**top1, **_pa(outs=0)})
    tl.step("Count 2-1", details=_pa(2, 1))
    tl.step("Single, runner on 1st", details={**_pa(first=True), "last_play": "Single to left"})
    tl.step("Double, runners on 2nd & 3rd", details=_pa(second=True, third=True))
    tl.step("Strikeout", details=_pa(outs=1, second=True, third=True))
    tl.step("Sac fly, run scores", details=_pa(outs=2, third=True),
            play=_runs(gid, 1, a, ScoreKind.RUN, 1, 1, "Sacrifice fly"))
    tl.step("Groundout, middle 1st", status=GameStatus.BREAK,
            details={"between_halves": True, **_pa(outs=3)})
    tl.step("Bottom 1st", status=LIVE, details={"half": "bottom", "between_halves": False, **_pa(outs=0)})
    tl.step("Walk", details=_pa(first=True))
    tl.step("Stolen base (no score change)", details=_pa(1, 0, second=True))
    tl.step("Partial data (bases missing)", details={"balls": None, "strikes": None, "bases": None})
    tl.step("Two-run home run", details=_pa(),
            play=_runs(gid, 2, h, ScoreKind.HOME_RUN, 2, 1, "2-run HR to center"))
    tl.step("Flyout", details=_pa(outs=1))
    tl.step("End 1st", status=GameStatus.BREAK, details={"between_halves": True, **_pa(outs=3)})
    tl.step("Top 2nd", status=LIVE,
            details={"inning": 2, "half": "top", "between_halves": False, **_pa(outs=0)})
    tl.step("Top 9th, 2 outs, full count",
            details={"inning": 9, **_pa(3, 2, outs=2, first=True)})
    tl.step("Final", status=GameStatus.FINAL,
            details={"between_halves": False, **_pa(outs=3), "balls": None, "strikes": None})
    return tl.frames


def lad_at_sf(base: datetime) -> list[Game]:
    gid = "mlb-lad-sf"
    tl = Timeline(_game(gid, "LAD", "SF", base - timedelta(hours=2), status=LIVE,
                        status_detail="Top 6th", home_score=3, away_score=1,
                        details=BaseballDetails(inning=6, half="top", between_halves=False,
                                                balls=1, strikes=1, outs=1,
                                                bases=Bases(first=True, second=True, third=True))))
    tl.step("Grand slam", details=_pa(outs=1),
            play=_runs(gid, 3, Side.AWAY, ScoreKind.HOME_RUN, 4, 6, "Grand slam"))
    tl.step("Groundout", details=_pa(outs=2))
    return tl.frames


def chc_at_stl(base: datetime) -> list[Game]:
    return [_game("mlb-chc-stl", "CHC", "STL", base + timedelta(hours=2),
                  status=GameStatus.SCHEDULED, status_detail="Scheduled")]


def hou_at_sea(base: datetime) -> list[Game]:
    return [_game("mlb-hou-sea", "HOU", "SEA", base - timedelta(hours=6), status=GameStatus.FINAL,
                  status_detail="Final", home_score=5, away_score=2,
                  details=BaseballDetails(inning=9, half="top", outs=3))]


SCENARIOS = [nyy_at_bos, lad_at_sf, chc_at_stl, hou_at_sea]
