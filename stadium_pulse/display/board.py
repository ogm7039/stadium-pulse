"""What the screen should say, decided without drawing anything.

``build_board`` turns the current game view into a small tree of plain values
(texts, flags, colours). ``render.py`` draws it. Keeping the decisions here
makes them testable as data and keeps the drawing code dumb.

Layout, like a TV score bug: two team rows on top (logo, abbreviation, score
on the team colour), a sport-specific panel below: the baseball diamond with
the runners, hockey period/clock/shots, the football field with the ball. The
screen does not flash or celebrate; the red score light does that.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, tzinfo

from stadium_pulse.core.orchestrator import GameView
from stadium_pulse.models import (
    BaseballDetails,
    Freshness,
    FootballDetails,
    Game,
    GameStatus,
    HockeyDetails,
    Side,
    Sport,
    Team,
)
from stadium_pulse.display.theme import RGB, matchup_fills, text_on
from stadium_pulse.sports.football.field import attack_direction, first_down_line, spot_label

UNKNOWN = "?"


@dataclass(frozen=True)
class RenderSettings:
    tz: tzinfo


# -- the tree ------------------------------------------------------------------

@dataclass(frozen=True)
class TeamRow:
    side: Side
    team: Team
    sport: Sport
    score: str  # "" before the game, "?" when unknown
    fill: RGB
    text: RGB


@dataclass(frozen=True)
class StatusPanel:
    """Before/after the game, or when play is held up."""

    headline: str
    detail: str | None = None
    tone: str = "normal"  # "normal" | "warn"


@dataclass(frozen=True)
class BaseballPanel:
    inning: int | None
    half: str | None  # "top" | "bottom"
    between: str | None  # "MID" | "END" between half-innings, else None
    bases: tuple[bool | None, bool | None, bool | None] | None  # 1st, 2nd, 3rd; None = unknown
    count: str | None  # "2-2"; None between half-innings
    outs: int | None
    show_outs: bool


@dataclass(frozen=True)
class HockeyPanel:
    period: str  # "2ND", "OT", "SO", "?"
    clock: str | None  # "12:41"; None during intermissions
    note: str | None  # "INTERMISSION"
    shots: tuple[int, int] | None  # (away, home)
    strength: str | None  # "POWER PLAY", "5 ON 3", "EMPTY NET"
    strength_side: Side | None  # whose colour the strength tag uses


@dataclass(frozen=True)
class FieldBar:
    """The field, home end zone on the left. Positions are 0..100 yards from it."""

    ball: float | None
    first_down: float | None
    attack: int | None  # +1 = the offense moves right, -1 = left
    left_zone: RGB  # home team's end zone colour
    right_zone: RGB  # away team's
    left_label: str  # home abbreviation, written in its end zone
    right_label: str


@dataclass(frozen=True)
class FootballPanel:
    quarter: str  # "3RD", "OT", "?"
    clock: str | None
    note: str | None  # "HALFTIME", "END 1ST"
    possession: Side | None
    down: str | None  # "2ND & 7", "1ST & GOAL"
    spot: str | None  # "GB 35", "50"
    field: FieldBar | None = None


Panel = StatusPanel | BaseballPanel | HockeyPanel | FootballPanel


@dataclass(frozen=True)
class Notice:
    """A full-screen notice instead of the scoreboard (WiFi setup)."""

    title: str
    lines: tuple[str, ...] = ()  # instructions above the highlight
    highlight: str | None = None  # e.g. the setup network's name, in a pill
    after: tuple[str, ...] = ()  # lines under the highlight
    warning: str | None = None  # e.g. why the last attempt failed


@dataclass(frozen=True)
class Board:
    rows: tuple[TeamRow, TeamRow] | None = None  # away, home
    panel: Panel | None = None
    footer: str | None = None  # data health, e.g. "DATA DELAYED"
    # Full-screen alternatives to the scoreboard:
    lines: tuple[str, ...] = field(default_factory=tuple)
    clock: str | None = None
    notice: Notice | None = None


# -- building ------------------------------------------------------------------

def build_board(
    view: GameView | None,
    now: datetime,
    settings: RenderSettings,
    message: list[str] | None = None,
) -> Board:
    if message:
        return Board(lines=tuple(message))
    if view is None or view.game is None:
        local = now.astimezone(settings.tz)
        clock = f"{local.hour % 12 or 12}:{local.minute:02d}"
        unavailable = view is not None and view.health.freshness is Freshness.UNAVAILABLE
        return Board(lines=("NO DATA, RETRYING",) if unavailable else ("NO GAMES",), clock=clock)

    game = view.game
    fills = dict(zip((Side.AWAY, Side.HOME), matchup_fills(game.away, game.home), strict=True))
    started = not (game.status.is_upcoming or game.status in (GameStatus.POSTPONED,
                                                              GameStatus.CANCELLED))
    rows = tuple(
        TeamRow(side=side, team=game.team(side), sport=game.sport,
                score=_score(game.score(side)) if started else "",
                fill=fills[side], text=text_on(fills[side]))
        for side in (Side.AWAY, Side.HOME)
    )
    return Board(rows=rows, panel=_panel(game, now, settings, fills),  # type: ignore[arg-type]
                 footer=_footer(view.health.freshness))


def _panel(game: Game, now: datetime, settings: RenderSettings,
           fills: dict[Side, RGB]) -> Panel:
    status = game.status
    if status.is_upcoming:
        time_text, day = format_start(game.scheduled_start, now, settings.tz)
        return StatusPanel(time_text, "PREGAME" if status is GameStatus.PREGAME else day)
    if status is GameStatus.POSTPONED:
        return StatusPanel("POSTPONED", tone="warn")
    if status is GameStatus.CANCELLED:
        return StatusPanel("CANCELLED", tone="warn")
    if status is GameStatus.FINAL:
        return StatusPanel("FINAL", _final_detail(game))
    if status is GameStatus.DELAYED:
        return StatusPanel("DELAYED", _delay_reason(game.status_detail), tone="warn")
    if status is GameStatus.UNKNOWN:
        return StatusPanel(UNKNOWN)
    d = game.details
    if isinstance(d, BaseballDetails):
        return _baseball(d)
    if isinstance(d, HockeyDetails):
        return _hockey(game, d)
    if isinstance(d, FootballDetails):
        return _football(game, d, fills)
    return StatusPanel(game.status_detail.upper() if game.status_detail else UNKNOWN)


def _baseball(d: BaseballDetails) -> BaseballPanel:
    between = None
    if d.between_halves:
        between = "MID" if d.half == "top" else "END"
    bases = (d.bases.first, d.bases.second, d.bases.third) if d.bases is not None else None
    count = None if d.between_halves else f"{_num(d.balls)}-{_num(d.strikes)}"
    return BaseballPanel(inning=d.inning, half=d.half, between=between, bases=bases, count=count,
                         outs=d.outs, show_outs=not d.between_halves)


def _hockey(game: Game, d: HockeyDetails) -> HockeyPanel:
    period = (d.period_label or (ordinal(d.period) if d.period else UNKNOWN)).upper()
    intermission = game.status is GameStatus.BREAK or bool(d.in_intermission)
    shots = (d.away_shots, d.home_shots)
    strength, side = _strength(d)
    return HockeyPanel(
        period=period,
        clock=None if intermission else (d.clock or UNKNOWN),
        note="INTERMISSION" if intermission else None,
        shots=shots if None not in shots else None,  # type: ignore[arg-type]
        strength=None if intermission else strength,
        strength_side=None if intermission else side,
    )


def _strength(d: HockeyDetails) -> tuple[str | None, Side | None]:
    """Pulled goalie first (it explains a 6-on-5), then a skater advantage."""
    if d.home_empty_net:
        return "EMPTY NET", Side.HOME
    if d.away_empty_net:
        return "EMPTY NET", Side.AWAY
    home, away = d.home_skaters, d.away_skaters
    if home is None or away is None or home == away:
        return None, None
    side = Side.HOME if home > away else Side.AWAY
    big, small = max(home, away), min(home, away)
    return ("POWER PLAY" if (big, small) == (5, 4) else f"{big} ON {small}"), side


def _football(game: Game, d: FootballDetails, fills: dict[Side, RGB]) -> FootballPanel:
    quarter = UNKNOWN if d.quarter is None else ("OT" if d.quarter == 5 else
                                                 f"{d.quarter - 4}OT" if d.quarter > 5 else
                                                 ordinal(d.quarter))
    note = None
    if d.in_halftime:
        note = "HALFTIME"
    elif game.status is GameStatus.BREAK:
        note = f"END {quarter}"
    possession = Side(d.possession) if d.possession else None
    if note:
        return FootballPanel(quarter=quarter, clock=None, note=note, possession=None, down=None,
                             spot=None)

    down = None
    if d.down is not None:
        to_go = "GOAL" if d.goal_to_go else _num(d.yards_to_go)
        down = f"{ordinal(d.down)} & {to_go}"
    spot = None
    if d.ball_yards_from_home_goal is not None:
        territory, line = spot_label(d.ball_yards_from_home_goal)
        spot = str(line) if territory is None else f"{game.team(territory).abbreviation} {line}"
    field = FieldBar(ball=d.ball_yards_from_home_goal, first_down=first_down_line(d),
                     attack=attack_direction(possession),
                     left_zone=fills[Side.HOME], right_zone=fills[Side.AWAY],
                     left_label=game.home.abbreviation, right_label=game.away.abbreviation)
    return FootballPanel(quarter=quarter, clock=d.clock or UNKNOWN, note=None,
                         possession=possession, down=down, spot=spot, field=field)


# -- small helpers ------------------------------------------------------------------

def _score(score: int | None) -> str:
    return UNKNOWN if score is None else str(score)


def _num(value: int | None) -> str:
    return UNKNOWN if value is None else str(value)


def _footer(freshness: Freshness) -> str | None:
    if freshness is Freshness.STALE:
        return "DATA DELAYED"
    if freshness is Freshness.UNAVAILABLE:
        return "NO LIVE DATA"
    return None


def _final_detail(game: Game) -> str | None:
    d = game.details
    if isinstance(d, HockeyDetails) and d.period_label \
            and d.period_label.upper() not in ("1ST", "2ND", "3RD"):
        return d.period_label.upper()  # "OT", "2OT", "SO"
    if isinstance(d, FootballDetails) and d.quarter is not None and d.quarter >= 5:
        return "OT" if d.quarter == 5 else f"{d.quarter - 4}OT"
    if isinstance(d, BaseballDetails) and d.inning is not None and d.inning > 9:
        return f"{d.inning} INNINGS"
    return None


def _delay_reason(detail: str | None) -> str | None:
    """"Delayed: Rain" -> "RAIN"."""
    if detail and ":" in detail:
        return detail.split(":", 1)[1].strip().upper() or None
    return None


def ordinal(n: int) -> str:
    suffix = "TH" if 10 <= n % 100 <= 20 else {1: "ST", 2: "ND", 3: "RD"}.get(n % 10, "TH")
    return f"{n}{suffix}"


def format_start(start: datetime, now: datetime, tz: tzinfo) -> tuple[str, str]:
    """('7:05 PM', 'TODAY' | 'TOMORROW' | 'TUE 10/20') in the device's timezone."""
    local, today = start.astimezone(tz), now.astimezone(tz).date()
    time_text = f"{local.hour % 12 or 12}:{local.minute:02d} {'AM' if local.hour < 12 else 'PM'}"
    if local.date() == today:
        day = "TODAY"
    elif local.date() == today + timedelta(days=1):
        day = "TOMORROW"
    else:
        day = f"{local:%a}".upper() + f" {local.month}/{local.day}"
    return time_text, day
