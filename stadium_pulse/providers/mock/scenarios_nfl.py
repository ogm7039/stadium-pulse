"""Scripted NFL games. Each factory receives the provider's start time."""

from __future__ import annotations

from datetime import datetime, timedelta

from stadium_pulse.models import (
    DataSource,
    FootballDetails,
    Game,
    GameStatus,
    ScoreKind,
    ScoringPlay,
    Side,
    Sport,
)
from stadium_pulse.providers.mock.teams import NFL_TEAMS
from stadium_pulse.providers.mock.timeline import Timeline
from stadium_pulse.sports.football.field import yards_from_home_goal

LIVE = GameStatus.IN_PROGRESS
H, A = Side.HOME, Side.AWAY


def _game(game_id: str, away: str, home: str, start: datetime, **kw: object) -> Game:
    return Game.model_validate(
        {
            "id": game_id,
            "sport": Sport.NFL,
            "home": NFL_TEAMS[home],
            "away": NFL_TEAMS[away],
            "scheduled_start": start,
            "source": DataSource.SIMULATED,
            "fetched_at": start,
            "scoring_plays": (),
            "details": FootballDetails(),
            **kw,
        }
    )


def _play(gid: str, n: int, side: Side, kind: ScoreKind, points: int, q: int, text: str) -> ScoringPlay:
    return ScoringPlay(id=f"{gid}-score-{n}", side=side, kind=kind, points=points, period=q,
                       description=text)


def _drive(poss: Side, territory: Side, yard_line: int, down: int | None, togo: int | None,
           **extra: object) -> dict[str, object]:
    ball = yards_from_home_goal(territory, yard_line)
    return {"possession": poss.value, "ball_yards_from_home_goal": ball, "down": down,
            "yards_to_go": togo, "goal_to_go": False, "red_zone": False, **extra}


def buf_at_ne(base: datetime) -> list[Game]:
    """Drives, possession changes, TD + XP, FG, provider lag, halftime, partial data, final."""
    gid = "nfl-buf-ne"
    tl = Timeline(_game(gid, "BUF", "NE", base + timedelta(minutes=5), status=GameStatus.PREGAME,
                        status_detail="Pregame", home_score=0, away_score=0))
    tl.step("Kickoff, BUF ball", status=LIVE,
            details={"quarter": 1, "clock": "15:00", "in_halftime": False, **_drive(A, A, 25, 1, 10)})
    tl.step("BUF 2nd & 4", details={"clock": "12:44", **_drive(A, A, 31, 2, 4)})
    tl.step("BUF crosses midfield", details={"clock": "10:02", **_drive(A, H, 45, 1, 10)})
    tl.step("BUF in the red zone", details={"clock": "07:30", **_drive(A, H, 12, 3, 2, red_zone=True)})
    tl.step("BUF touchdown", details={"clock": "06:55", **_drive(A, H, 15, None, None)},
            play=_play(gid, 1, A, ScoreKind.TOUCHDOWN, 6, 1, "12 yd pass"))
    tl.step("BUF extra point good", details={"clock": "06:55"},
            play=_play(gid, 2, A, ScoreKind.EXTRA_POINT, 1, 1, "Kick good"))
    tl.step("Kickoff, NE ball", details={"clock": "06:50", **_drive(H, H, 25, 1, 10)})
    tl.step("NE 2nd & 6", details={"clock": "02:10", **_drive(H, H, 41, 2, 6)})
    tl.step("Start of Q2", details={"quarter": 2, "clock": "15:00", **_drive(H, A, 38, 1, 10)})
    tl.step("NE field goal", details={"clock": "11:00", **_drive(H, A, 20, None, None)},
            play=_play(gid, 3, H, ScoreKind.FIELD_GOAL, 3, 2, "38 yd FG"))
    tl.step("Kickoff, BUF ball", details={"clock": "10:55", **_drive(A, A, 25, 1, 10)})
    tl.step("Partial data (ball spot missing)",
            details={"clock": "08:30", "ball_yards_from_home_goal": None, "down": None,
                     "yards_to_go": None})
    tl.step("BUF punt, NE pinned deep", details={"clock": "06:01", **_drive(H, H, 10, 1, 10)})
    tl.step("Halftime", status=GameStatus.BREAK,
            details={"clock": "00:00", "in_halftime": True, "possession": None, "down": None,
                     "yards_to_go": None, "ball_yards_from_home_goal": None})
    tl.step("Start of Q3, NE ball", status=LIVE,
            details={"quarter": 3, "clock": "15:00", "in_halftime": False, **_drive(H, H, 25, 1, 10)})
    tl.step("NE score update, play details lag", details={"clock": "13:20", **_drive(H, A, 3, None, None)},
            home_score=9)
    tl.step("NE touchdown details arrive", details={"clock": "13:20"},
            play=_play(gid, 4, H, ScoreKind.TOUCHDOWN, 6, 3, "75 yd run"), add_play_points=False)
    tl.step("NE extra point good", details={"clock": "13:20", **_drive(H, A, 15, None, None)},
            play=_play(gid, 5, H, ScoreKind.EXTRA_POINT, 1, 3, "Kick good"))
    tl.step("Q4: BUF 3rd & goal", details={"quarter": 4, "clock": "02:00",
                                          **_drive(A, H, 8, 3, 8, goal_to_go=True, red_zone=True)})
    tl.step("Turnover on downs, NE ball", details={"clock": "01:52", **_drive(H, H, 6, 1, 10)})
    tl.step("Final", status=GameStatus.FINAL,
            details={"clock": "00:00", "possession": None, "down": None, "yards_to_go": None,
                     "ball_yards_from_home_goal": None})
    return tl.frames


def kc_at_den(base: datetime) -> list[Game]:
    gid = "nfl-kc-den"
    tl = Timeline(_game(gid, "KC", "DEN", base - timedelta(hours=2), status=LIVE,
                        status_detail="3rd quarter", home_score=10, away_score=17,
                        details=FootballDetails(quarter=3, clock="09:12", in_halftime=False,
                                                **_drive(A, H, 40, 2, 7))))
    tl.step("Interception, DEN ball", details={"clock": "08:50", **_drive(H, H, 22, 1, 10)})
    tl.step("DEN 3rd & 3", details={"clock": "06:31", **_drive(H, H, 48, 3, 3)})
    return tl.frames


def phi_at_dal(base: datetime) -> list[Game]:
    return [_game("nfl-phi-dal", "PHI", "DAL", base + timedelta(hours=5),
                  status=GameStatus.SCHEDULED, status_detail="Scheduled")]


def gb_at_chi(base: datetime) -> list[Game]:
    return [_game("nfl-gb-chi", "GB", "CHI", base - timedelta(hours=5), status=GameStatus.FINAL,
                  status_detail="Final", home_score=20, away_score=24,
                  details=FootballDetails(quarter=4, clock="00:00"))]


SCENARIOS = [buf_at_ne, kc_at_den, phi_at_dal, gb_at_chi]
