"""Scripted NHL games. Each factory receives the provider's start time."""

from __future__ import annotations

from datetime import datetime, timedelta

from stadium_pulse.models import (
    DataSource,
    Game,
    GameStatus,
    HockeyDetails,
    ScoreKind,
    ScoringPlay,
    Side,
    Sport,
)
from stadium_pulse.providers.mock.teams import NHL_TEAMS
from stadium_pulse.providers.mock.timeline import Timeline

LIVE = GameStatus.IN_PROGRESS


def _game(game_id: str, away: str, home: str, start: datetime, **kw: object) -> Game:
    return Game.model_validate(
        {
            "id": game_id,
            "sport": Sport.NHL,
            "home": NHL_TEAMS[home],
            "away": NHL_TEAMS[away],
            "scheduled_start": start,
            "source": DataSource.SIMULATED,
            "fetched_at": start,
            "scoring_plays": (),
            "details": HockeyDetails(),
            **kw,
        }
    )


def _goal(game_id: str, n: int, side: Side, period: int, text: str) -> ScoringPlay:
    return ScoringPlay(
        id=f"{game_id}-goal-{n}",
        side=side,
        kind=ScoreKind.GOAL,
        points=1,
        period=period,
        description=text,
    )


def bos_at_tor(base: datetime) -> list[Game]:
    """Full game: goals, provider lag, intermissions, partial data, empty net, final."""
    gid = "nhl-bos-tor"
    a, h = Side.AWAY, Side.HOME
    tl = Timeline(
        _game(gid, "BOS", "TOR", base + timedelta(minutes=5), status=GameStatus.PREGAME,
              status_detail="Pregame", home_score=0, away_score=0)
    )
    p1 = {"period": 1, "period_label": "1st", "in_intermission": False, "clock_running": True}
    tl.step("Puck drop", status=LIVE, details={**p1, "clock": "20:00", "home_skaters": 5, "away_skaters": 5,
                                                "away_shots": 0, "home_shots": 0})
    tl.step("P1 clock runs", details={"clock": "14:32", "away_shots": 4, "home_shots": 3})
    tl.step("BOS goal (confirmed)", details={"clock": "11:05", "away_shots": 6},
            play=_goal(gid, 1, a, 1, "Wrist shot"))
    tl.step("TOR power play", details={"clock": "06:40", "home_skaters": 5, "away_skaters": 4,
                                       "home_shots": 7})
    tl.step("1st intermission", status=GameStatus.BREAK,
            details={"clock": "00:00", "clock_running": False, "in_intermission": True,
                     "home_skaters": 5, "away_skaters": 5})
    tl.step("Start of 2nd", status=LIVE,
            details={"period": 2, "period_label": "2nd", "clock": "20:00",
                     "clock_running": True, "in_intermission": False})
    tl.step("TOR score update, play details lag", details={"clock": "12:10", "away_shots": 14,
                                                                 "home_shots": 15}, home_score=1)
    tl.step("TOR goal details arrive", details={"clock": "11:58"},
            play=_goal(gid, 2, h, 2, "Deflection"), add_play_points=False)
    tl.step("Partial data (clock/period missing)", details={"clock": None, "period": None, "period_label": None})
    tl.step("BOS goal (confirmed)", details={"period": 2, "period_label": "2nd", "clock": "03:21"},
            play=_goal(gid, 3, a, 2, "Snap shot"))
    tl.step("2nd intermission", status=GameStatus.BREAK,
            details={"clock": "00:00", "clock_running": False, "in_intermission": True})
    tl.step("Start of 3rd", status=LIVE,
            details={"period": 3, "period_label": "3rd", "clock": "20:00",
                     "clock_running": True, "in_intermission": False})
    tl.step("TOR pulls goalie", details={"clock": "02:40", "home_skaters": 6, "home_empty_net": True,
                                         "away_shots": 27, "home_shots": 33})
    tl.step("BOS empty-net goal", details={"clock": "01:12"}, play=_goal(gid, 4, a, 3, "Empty net"))
    tl.step("Final", status=GameStatus.FINAL,
            details={"clock": "00:00", "clock_running": False, "home_skaters": None,
                     "away_skaters": None, "home_empty_net": None})
    return tl.frames


def nyr_at_mtl(base: datetime) -> list[Game]:
    gid = "nhl-nyr-mtl"
    tl = Timeline(
        _game(gid, "NYR", "MTL", base - timedelta(minutes=50), status=LIVE,
              status_detail="2nd period", home_score=2, away_score=2,
              scoring_plays=(), details=HockeyDetails(period=2, period_label="2nd", clock="10:00",
                                                      clock_running=True, in_intermission=False))
    )
    tl.step("MTL goal", details={"clock": "08:14"}, play=_goal(gid, 5, Side.HOME, 2, "Rebound"))
    tl.step("2nd period", details={"clock": "04:02"})
    return tl.frames


def chi_at_det(base: datetime) -> list[Game]:
    return [_game("nhl-chi-det", "CHI", "DET", base + timedelta(hours=3),
                  status=GameStatus.SCHEDULED, status_detail="Scheduled")]


def col_at_vgk(base: datetime) -> list[Game]:
    return [_game("nhl-col-vgk", "COL", "VGK", base - timedelta(hours=4), status=GameStatus.FINAL,
                  status_detail="Final/OT", home_score=3, away_score=4,
                  details=HockeyDetails(period=4, period_label="OT", clock="00:00",
                                        clock_running=False))]


SCENARIOS = [bos_at_tor, nyr_at_mtl, chi_at_det, col_at_vgk]
