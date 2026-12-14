"""LCD scoreboard: what each board says (data), plus smoke and pixel checks of
the drawing and the controller's redraw-only-on-change behaviour."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from PIL import Image

from stadium_pulse.core.clock import ManualClock
from stadium_pulse.core.orchestrator import GameView
from stadium_pulse.display.base import DisplayController
from stadium_pulse.display.board import (
    BaseballPanel,
    Board,
    FootballPanel,
    HockeyPanel,
    RenderSettings,
    StatusPanel,
    build_board,
    format_start,
)
from stadium_pulse.display.render import render_board
from stadium_pulse.display.theme import DIM, HEIGHT, LIGHT, NEUTRAL, WIDTH, matchup_fills, text_on
from stadium_pulse.models import DataHealth, Freshness, Game, GameRef, GameStatus, Side, Sport, Team
from stadium_pulse.providers.mock import DEFAULT_SCENARIOS
from tests.helpers import T0, make_game

UTC_SETTINGS = RenderSettings(tz=UTC)


def view(game: Game | None, freshness: Freshness = Freshness.FRESH) -> GameView:
    ref = GameRef(sport=game.sport, game_id=game.id) if game else None
    return GameView(ref=ref, reason=None, game=game, health=DataHealth(freshness=freshness))


def board(game: Game, **kw: Any) -> Board:
    return build_board(view(game, **kw), T0, UTC_SETTINGS)


def mlb(**details: Any) -> Game:
    return make_game(sport=Sport.MLB, home_score=2, away_score=1,
                     details={"kind": "mlb", "inning": 3, "half": "top", "between_halves": False,
                              **details})


# -- every scenario renders ------------------------------------------------------

@pytest.mark.parametrize("sport", list(Sport))
def test_every_scenario_frame_renders(sport: Sport) -> None:
    for factory in DEFAULT_SCENARIOS[sport]:
        for game in factory(T0):
            for freshness in (Freshness.FRESH, Freshness.STALE):
                image = render_board(board(game, freshness=freshness))
                assert image.size == (WIDTH, HEIGHT) and image.mode == "RGB"


def test_idle_and_message_boards() -> None:
    idle = build_board(None, T0, UTC_SETTINGS)
    assert idle.rows is None and idle.lines == ("NO GAMES",) and idle.clock == "11:00"
    down = build_board(view(None, Freshness.UNAVAILABLE), T0, UTC_SETTINGS)
    assert down.lines == ("NO DATA, RETRYING",)
    message = build_board(None, T0, UTC_SETTINGS, message=["HELLO"])
    assert message.lines == ("HELLO",) and message.clock is None
    for b in (idle, down, message):
        assert render_board(b).size == (WIDTH, HEIGHT)


# -- team rows ---------------------------------------------------------------------

def test_rows_before_and_during_the_game() -> None:
    upcoming = board(make_game(sport=Sport.MLB, status=GameStatus.SCHEDULED, start=T0 + timedelta(hours=2)))
    assert [r.score for r in upcoming.rows] == ["", ""]
    assert upcoming.panel == StatusPanel("1:00 AM", "TOMORROW")
    live = board(make_game(sport=Sport.NHL, away_score=None, home_score=3))
    assert [r.score for r in live.rows] == ["?", "3"]  # unknown, never 0
    assert [r.team.abbreviation for r in live.rows] == ["BOS", "TOR"]


def test_row_colours_stay_apart_and_readable() -> None:
    navy = Team(id="a", abbreviation="AAA", name="A", primary_color="#0C2340", secondary_color="#C4CED4")
    navy2 = Team(id="b", abbreviation="BBB", name="B", primary_color="#0C2341", secondary_color="#BD3039")
    black = Team(id="c", abbreviation="CCC", name="C", primary_color="#000000")
    away, home = matchup_fills(navy, navy2)
    assert home == (0xBD, 0x30, 0x39)  # the home team switches to its secondary
    assert matchup_fills(black, navy)[0] == NEUTRAL  # black would vanish on the black screen
    assert text_on((255, 184, 28)) != text_on((12, 35, 64))  # dark text on gold, light on navy


def test_stale_data_footer() -> None:
    assert board(mlb(), freshness=Freshness.STALE).footer == "DATA DELAYED"
    assert board(mlb()).footer is None


# -- baseball ----------------------------------------------------------------------

def test_baseball_panel() -> None:
    p = board(mlb(balls=2, strikes=1, outs=1,
                  bases={"first": True, "second": False, "third": True})).panel
    assert isinstance(p, BaseballPanel)
    assert (p.inning, p.half, p.between) == (3, "top", None)
    assert p.bases == (True, False, True) and p.count == "2-1" and p.outs == 1 and p.show_outs


def test_baseball_unknowns_stay_unknown() -> None:
    p = board(mlb(balls=None, strikes=2, outs=None, bases=None)).panel
    assert p.count == "?-2" and p.outs is None and p.bases is None


def test_baseball_between_halves_hides_the_count() -> None:
    p = board(mlb(half="top", between_halves=True, outs=3)).panel
    assert p.between == "MID" and p.count is None and not p.show_outs
    assert board(mlb(half="bottom", between_halves=True)).panel.between == "END"


def test_base_pixels_runner_empty_unknown() -> None:
    # Centre of second base in render.py's diamond.
    def second_base(bases: dict[str, bool] | None) -> tuple[int, int, int]:
        image = render_board(board(mlb(bases=bases)))
        return image.getpixel((230, 472))  # centre of second base

    assert second_base({"first": False, "second": True, "third": False}) == LIGHT
    assert second_base({"first": False, "second": False, "third": False}) == DIM
    assert second_base(None) == (0, 0, 0)  # unknown: outline only


def test_extra_innings_final() -> None:
    final = board(mlb(inning=11).model_copy(update={"status": GameStatus.FINAL}))
    assert final.panel == StatusPanel("FINAL", "11 INNINGS")


# -- hockey ----------------------------------------------------------------------------

def nhl(status: GameStatus = GameStatus.IN_PROGRESS, **details: Any) -> Game:
    return make_game(sport=Sport.NHL, status=status, home_score=1, away_score=1,
                     details={"kind": "nhl", "period": 2, "period_label": "2nd", "clock": "12:41",
                              "in_intermission": False, **details})


@pytest.mark.parametrize(("details", "strength", "side"), [
    ({"home_skaters": 5, "away_skaters": 4}, "POWER PLAY", Side.HOME),
    ({"home_skaters": 3, "away_skaters": 5}, "5 ON 3", Side.AWAY),
    ({"home_skaters": 6, "away_skaters": 5, "home_empty_net": True}, "EMPTY NET", Side.HOME),
    ({"home_skaters": 5, "away_skaters": 5}, None, None),
    ({}, None, None),  # unknown strength shows nothing
])
def test_hockey_strength(details: dict[str, Any], strength: str | None, side: Side | None) -> None:
    p = board(nhl(**details)).panel
    assert isinstance(p, HockeyPanel)
    assert (p.strength, p.strength_side) == (strength, side)


def test_hockey_clock_shots_and_intermission() -> None:
    p = board(nhl(away_shots=21, home_shots=18)).panel
    assert (p.period, p.clock, p.shots, p.note) == ("2ND", "12:41", (21, 18), None)
    assert board(nhl(away_shots=21)).panel.shots is None  # half-known shots are hidden
    p = board(nhl(GameStatus.BREAK, in_intermission=True, home_skaters=5, away_skaters=4)).panel
    assert (p.clock, p.note, p.strength) == (None, "INTERMISSION", None)


def test_hockey_finals() -> None:
    assert board(nhl(GameStatus.FINAL, period=4, period_label="OT")).panel == StatusPanel("FINAL", "OT")
    assert board(nhl(GameStatus.FINAL, period=5, period_label="SO")).panel == StatusPanel("FINAL", "SO")
    assert board(nhl(GameStatus.FINAL, period=3, period_label="3rd")).panel == StatusPanel("FINAL")


# -- football ------------------------------------------------------------------------------

def nfl(**details: Any) -> FootballPanel:
    game = make_game(sport=Sport.NFL, home_score=7, away_score=3,
                     details={"kind": "nfl", "quarter": 3, "clock": "7:12", **details})
    panel = build_board(view(game), T0, UTC_SETTINGS).panel
    assert isinstance(panel, FootballPanel)
    return panel


def test_football_down_spot_and_possession() -> None:
    # Away (BOS) has the ball on the home (TOR) 35, 2nd & 7.
    p = nfl(possession="away", down=2, yards_to_go=7, ball_yards_from_home_goal=35)
    assert (p.quarter, p.clock, p.possession, p.down, p.spot) == ("3RD", "7:12", Side.AWAY, "2ND & 7", "TOR 35")
    assert nfl(possession="home", down=1, ball_yards_from_home_goal=50).spot == "50"


def test_football_goal_to_go() -> None:
    p = nfl(possession="away", down=1, yards_to_go=4, goal_to_go=True, ball_yards_from_home_goal=4)
    assert p.down == "1ST & GOAL" and p.spot == "TOR 4"


def test_football_field_bar() -> None:
    # Away ball on the home 35, 2nd & 7: away attacks toward the home end zone (left).
    p = nfl(possession="away", down=2, yards_to_go=7, ball_yards_from_home_goal=35)
    assert p.field is not None
    assert (p.field.ball, p.field.first_down, p.field.attack) == (35, 28, -1)
    assert p.field.left_label != p.field.right_label  # home on the left, away on the right
    unknown = nfl(possession=None, ball_yards_from_home_goal=None).field
    assert unknown is not None and unknown.ball is None and unknown.attack is None


def test_football_screen_draws_the_field() -> None:
    game = make_game(sport=Sport.NFL, details={"kind": "nfl", "quarter": 3, "clock": "7:12",
                                               "possession": "away", "down": 2, "yards_to_go": 7,
                                               "ball_yards_from_home_goal": 35})
    image = render_board(board(game))
    panel = image.crop((0, HEIGHT // 2, WIDTH, HEIGHT)).convert("RGB")  # bottom half
    greens = [px for px in panel.getdata() if px[1] > 60 and px[1] > px[0] * 1.5 and px[1] > px[2] * 1.5]
    assert len(greens) > 5000  # the turf


def test_football_unknowns_and_halftime() -> None:
    p = nfl(possession=None, down=None, ball_yards_from_home_goal=None)
    assert p.possession is None and p.down is None and p.spot is None
    assert nfl(down=3, yards_to_go=None, possession="home").down == "3RD & ?"
    assert nfl(in_halftime=True).note == "HALFTIME"
    assert nfl(quarter=5).quarter == "OT"


# -- start times ------------------------------------------------------------------------------

def test_start_time_formatting() -> None:
    assert format_start(T0 + timedelta(minutes=5), T0, UTC) == ("11:05 PM", "TODAY")
    assert format_start(T0 + timedelta(days=3), T0, UTC) == ("11:00 PM", "THU 10/22")


# -- controller ---------------------------------------------------------------------------------

class RecordingSink:
    name = "recording"

    def __init__(self) -> None:
        self.frames: list[Image.Image] = []

    async def show(self, frame: Image.Image) -> None:
        self.frames.append(frame)

    async def close(self) -> None:
        pass


def controller(brightness: int = 100) -> tuple[DisplayController, RecordingSink, ManualClock]:
    sink, clock = RecordingSink(), ManualClock(T0)
    return DisplayController(sink, clock, lambda: UTC_SETTINGS, lambda: brightness), sink, clock


async def test_redraws_only_when_the_picture_changes() -> None:
    display, sink, clock = controller()
    game = mlb(balls=0, strikes=0)
    display.set_view(view(game))
    await display.tick()
    await display.tick()
    # A new poll of the same state (only fetched_at differs) is not a redraw.
    display.set_view(view(game.model_copy(update={"fetched_at": T0 + timedelta(seconds=10)})))
    clock.advance(10)
    await display.tick()
    assert len(sink.frames) == 1
    display.set_view(view(mlb(balls=1, strikes=0)))
    await display.tick()
    assert len(sink.frames) == 2


async def test_message_then_back_to_the_game() -> None:
    display, sink, clock = controller()
    display.set_view(view(mlb()))
    display.show_message(["HELLO"], seconds=5)
    await display.tick()
    clock.advance(6)
    await display.tick()
    assert len(sink.frames) == 2 and sink.frames[0].tobytes() != sink.frames[1].tobytes()


async def test_brightness_dims_the_frame() -> None:
    full, dim = controller(100)[0], controller(40)[0]
    for d in (full, dim):
        d.set_view(view(mlb()))
    bright = max(full.compose().convert("L").getdata())
    assert max(dim.compose().convert("L").getdata()) < bright * 0.5


# -- logos ------------------------------------------------------------------------------------------

def _png(color: tuple[int, int, int, int]) -> bytes:
    import io
    buffer = io.BytesIO()
    Image.new("RGBA", (500, 500), color).save(buffer, format="PNG")
    return buffer.getvalue()


def test_logo_urls_use_espn_codes() -> None:
    from stadium_pulse.display.logos import logo_url
    team = lambda abbr: Team(id="x", abbreviation=abbr, name=abbr)  # noqa: E731
    assert logo_url(Sport.NHL, team("TBL")) == "https://a.espncdn.com/i/teamlogos/nhl/500/tb.png"
    assert logo_url(Sport.NHL, team("TBL"), on_dark=True) == \
        "https://a.espncdn.com/i/teamlogos/nhl/500-dark/tb.png"
    assert logo_url(Sport.MLB, team("CWS")) == "https://a.espncdn.com/i/teamlogos/mlb/500/chw.png"
    assert logo_url(Sport.NFL, team("KC")) == "https://a.espncdn.com/i/teamlogos/nfl/500/kc.png"


async def test_logos_download_once_cache_and_redraw(tmp_path: Any) -> None:
    import httpx

    from stadium_pulse.display.logos import LogoStore
    requests: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request.url.path)
        if request.url.path.endswith("/bos.png"):
            return httpx.Response(200, content=_png((255, 184, 28, 255)))
        return httpx.Response(404)

    clock = ManualClock(T0)
    store = LogoStore(tmp_path, clock, httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    bos, tor = (Team(id=a, abbreviation=a, name=a) for a in ("BOS", "TOR"))
    assert store.get(Sport.NHL, bos) is None and store.get(Sport.NHL, tor) is None  # queued
    assert await store.fetch_wanted() == 1 and store.version == 1
    logo = store.get(Sport.NHL, bos)
    assert logo is not None and max(logo.size) == 240  # stored shrunk
    assert (tmp_path / "240" / "nhl" / "BOS.png").exists()
    assert store.get(Sport.NHL, bos, on_dark=True) is None  # the dark version is separate
    # A failed logo is not retried on every frame.
    # Only BOS's dark version arrives; the failed TOR is not retried yet.
    assert store.get(Sport.NHL, tor) is None and await store.fetch_wanted() == 1
    assert requests.count("/i/teamlogos/nhl/500/tor.png") == 1
    clock.advance(7 * 3600)
    store.get(Sport.NHL, tor)
    await store.fetch_wanted()
    assert requests.count("/i/teamlogos/nhl/500/tor.png") == 2
    # A new store finds the cached file without the network.
    offline = LogoStore(tmp_path, clock, httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    assert offline.get(Sport.NHL, bos) is not None
    assert offline.get(Sport.MLB, Team(id="t", abbreviation="TBD", name="TB/CLE")) is None


def test_rows_fill_the_height_and_logos_sit_on_the_team_colour() -> None:
    asked: list[tuple[str, bool]] = []
    logo = Image.new("RGBA", (200, 200), (255, 0, 0, 0))
    logo.paste((255, 0, 0, 255), (60, 60, 140, 140))  # opaque centre, transparent edge

    def lookup(sport: Sport, team: Team, on_dark: bool) -> Image.Image:
        asked.append((team.abbreviation, on_dark))
        return logo

    navy = Team(id="n", abbreviation="NAV", name="Navy", primary_color="#0C2340")
    gold = Team(id="g", abbreviation="GLD", name="Gold", primary_color="#FFB81C")
    game = make_game(sport=Sport.NHL).model_copy(update={"away": navy, "home": gold})
    image = render_board(board(game), logos=lookup)
    assert asked == [("NAV", True), ("GLD", False)]  # dark-background logo on navy
    # Rows: away 0..180, home 180..360, full width, edge to edge.
    assert image.getpixel((300, 1)) == (12, 35, 64)  # away colour reaches the top edge
    assert image.getpixel((0, 80)) == (12, 35, 64)  # and the left edge
    assert image.getpixel((WIDTH - 1, 80)) == (12, 35, 64)  # and the right edge
    assert image.getpixel((300, 354)) == (255, 184, 28)  # home row ends at mid-screen
    assert image.getpixel((300, 366)) == (0, 0, 0)  # panel area below is black
    # Away row: logo box x 32..172, y 20..160 (no white tile behind it).
    assert image.getpixel((102, 90)) == (255, 0, 0)  # opaque part of the logo
    assert image.getpixel((36, 24)) == (12, 35, 64)  # transparent part shows the row colour


def test_similar_reds_split_apart() -> None:
    # Real ESPN colours from Monday Night Football: burgundy WSH vs red SF.
    wsh = Team(id="28", abbreviation="WSH", name="WSH", primary_color="#5A1414", secondary_color="#FFB612")
    sf = Team(id="25", abbreviation="SF", name="SF", primary_color="#AA0000", secondary_color="#B3995D")
    assert matchup_fills(wsh, sf) == ((0x5A, 0x14, 0x14), (0xB3, 0x99, 0x5D))  # SF goes gold


def test_teal_and_navy_stay_as_they_are() -> None:
    # SJS teal vs TOR navy look different enough; TOR must not switch to white.
    sjs = Team(id="28", abbreviation="SJS", name="SJS", primary_color="#006D75", secondary_color="#EA7200")
    tor = Team(id="10", abbreviation="TOR", name="TOR", primary_color="#00205B", secondary_color="#FFFFFF")
    assert matchup_fills(sjs, tor) == ((0x00, 0x6D, 0x75), (0x00, 0x20, 0x5B))
