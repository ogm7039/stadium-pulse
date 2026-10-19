from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from stadium_pulse.core.clock import ManualClock
from stadium_pulse.core.events import GoalScored, RunsScored, TouchdownScored
from stadium_pulse.core.orchestrator import GameView
from stadium_pulse.display.base import DisplayController
from stadium_pulse.display.browser_simulator import SimulatorSink
from stadium_pulse.display.celebrations import Celebration, celebration_for
from stadium_pulse.display.draw import draw_text
from stadium_pulse.display.fonts import DIGITS, SMALL
from stadium_pulse.display.framebuffer import (
    BLACK,
    HEIGHT,
    WIDTH,
    FrameBuffer,
    luminance,
    readable,
)
from stadium_pulse.display.layouts import baseball, football, hockey
from stadium_pulse.display.layouts.common import RenderSettings, format_start
from stadium_pulse.display.renderer import render_view
from stadium_pulse.models import (
    BaseballDetails,
    DataHealth,
    FootballDetails,
    Freshness,
    GameRef,
    HockeyDetails,
    Side,
    Sport,
)
from stadium_pulse.providers.mock import DEFAULT_SCENARIOS
from tests.helpers import T0, make_game

SETTINGS = RenderSettings(tz=UTC)


def view_of(game, freshness: Freshness = Freshness.FRESH) -> GameView:  # noqa: ANN001
    return GameView(ref=GameRef(sport=game.sport, game_id=game.id), reason=None, game=game,
                    health=DataHealth(freshness=freshness))


@pytest.fixture
def out_of_bounds(monkeypatch: pytest.MonkeyPatch) -> list[tuple[int, int]]:
    """Record every attempt to draw outside the physical panel."""
    misses: list[tuple[int, int]] = []
    original = FrameBuffer.set

    def checked(self: FrameBuffer, x: int, y: int, color) -> None:  # noqa: ANN001
        if not self.in_bounds(x, y):
            misses.append((x, y))
        original(self, x, y, color)

    monkeypatch.setattr(FrameBuffer, "set", checked)
    return misses


def test_font_glyph_dimensions() -> None:
    for font in (SMALL, DIGITS):
        for ch, rows in font.glyphs.items():
            assert len(rows) == font.height, ch
            assert all(len(r) == font.width for r in rows), ch
    assert SMALL.text_width("BOS") == 11
    assert SMALL.text_width("") == 0


def test_framebuffer_basics() -> None:
    fb = FrameBuffer()
    assert (fb.width, fb.height) == (WIDTH, HEIGHT) == (64, 32)
    fb.set(100, 100, (1, 2, 3))  # clipped, no error
    fb.set(5, 6, (10, 20, 30))
    assert fb.get(5, 6) == (10, 20, 30)
    assert len(fb.to_bytes()) == 64 * 32 * 3
    assert fb.dimmed(0.5).get(5, 6) == (5, 10, 15)
    with pytest.raises(IndexError):
        fb.get(64, 0)


@pytest.mark.parametrize("sport", list(Sport))
def test_every_scenario_frame_fits_the_panel(sport: Sport, out_of_bounds: list) -> None:
    for factory in DEFAULT_SCENARIOS[sport]:
        for frame in factory(T0):
            for freshness in (Freshness.FRESH, Freshness.STALE):
                fb = render_view(view_of(frame, freshness), T0, SETTINGS)
                assert fb.lit_pixels(), frame.status_detail
    assert out_of_bounds == []


def test_celebrations_and_idle_fit(out_of_bounds: list) -> None:
    game = make_game(home_score=1, away_score=0)
    for lines in (("GOAL!",), ("TOUCH", "DOWN!"), ("GRAND", "SLAM!"), ("12 RUNS",)):
        fb = FrameBuffer()
        Celebration(lines, (255, 0, 0), T0, 5, caption="BOS").render(fb, T0)
    render_view(None, T0, SETTINGS)
    render_view(GameView(ref=None, reason=None, game=None,
                         health=DataHealth(freshness=Freshness.UNAVAILABLE)), T0, SETTINGS)
    render_view(view_of(game), T0, SETTINGS, message=["HELLO", "WORLD"])
    assert out_of_bounds == []


def test_text_alignment() -> None:
    fb = FrameBuffer()
    width = draw_text(fb, 62, 0, "12", (255, 255, 255), align="right")
    assert width == 7
    lit = fb.lit_pixels()
    assert max(x for x, _ in lit) == 62


def test_dark_team_colours_are_lifted() -> None:
    navy = readable("#002244", None)
    assert luminance(navy) >= 69
    assert readable(None, None) == (255, 255, 255)
    assert readable("#000000", "#FFB81C") == (0xFF, 0xB8, 0x1C)


def test_matchup_colours_stay_distinguishable() -> None:
    from stadium_pulse.display.framebuffer import distance
    from stadium_pulse.display.layouts.common import MIN_TEAM_COLOR_DISTANCE, side_color
    from stadium_pulse.providers.mock.teams import NFL_TEAMS
    from stadium_pulse.models import Team

    for away, home in [("BUF", "NE"), ("KC", "DEN"), ("NE", "NE")]:
        game = make_game(sport=Sport.NFL).model_copy(
            update={"away": NFL_TEAMS[away], "home": NFL_TEAMS[home]})
        a, h = side_color(game, Side.AWAY), side_color(game, Side.HOME)
        assert distance(a, h) >= MIN_TEAM_COLOR_DISTANCE or h == (255, 255, 255)
    plain = Team(id="x", abbreviation="X", name="X")
    assert side_color(make_game().model_copy(update={"away": plain, "home": plain}),
                      Side.HOME) == (255, 255, 255)


def test_start_time_formatting() -> None:
    now = datetime(2026, 10, 19, 12, 0, tzinfo=UTC)
    assert format_start(now + timedelta(hours=7, minutes=5), now, UTC) == ("7:05 PM", "TODAY")
    assert format_start(now + timedelta(days=1), now, UTC)[1] == "TMRW"
    assert format_start(now + timedelta(days=3), now, UTC)[1] == "THU 10/22"


def test_missing_values_render_as_unknown_not_zero() -> None:
    assert hockey.period_text(HockeyDetails()) == "--"
    assert hockey.period_text(HockeyDetails(period=4)) == "OT"
    assert football.quarter_text(None) == "--"
    nfl = make_game(sport=Sport.NFL)
    d = FootballDetails(down=3, yards_to_go=None, ball_yards_from_home_goal=None)
    assert football.down_text(nfl, d) == "3&?"
    assert football.down_text(nfl, FootballDetails()) is None
    assert baseball.inning_text(BaseballDetails()) == "--"
    assert baseball.inning_text(BaseballDetails(inning=7, half="bottom")) == "BOT 7"
    assert baseball.inning_text(BaseballDetails(inning=7, half="top", between_halves=True)) == "MID 7"


def test_unknown_bases_drawn_differently_from_empty() -> None:
    def bases_region(details: BaseballDetails) -> bytes:
        fb = FrameBuffer()
        baseball.draw_bases(fb, details)
        return fb.to_bytes()

    empty = BaseballDetails(bases={"first": False, "second": False, "third": False})
    assert bases_region(BaseballDetails(bases=None)) != bases_region(empty)
    occupied = BaseballDetails(bases={"first": True, "second": False, "third": False})
    fb = FrameBuffer()
    baseball.draw_bases(fb, occupied)
    assert fb.get(*(c + 2 for c in baseball.FIRST_BASE)) != BLACK  # diamond centre filled


def test_hockey_strength_text() -> None:
    game = make_game()
    assert hockey.strength_text(game, HockeyDetails(home_skaters=5, away_skaters=4)) == "PP TOR"
    assert hockey.strength_text(game, HockeyDetails(away_empty_net=True)) == "EN BOS"
    assert hockey.strength_text(game, HockeyDetails()) is None


def test_celebration_mapping() -> None:
    game = make_game(home_score=1, away_score=0)
    common = dict(game_id=game.id, sport=game.sport, at=T0, side=Side.HOME, confirmed=True)
    goal = celebration_for(GoalScored(**common), game, T0, 6)
    assert goal is not None and goal.lines == ("GOAL!",) and goal.caption == "TOR"
    assert celebration_for(TouchdownScored(**common), game, T0, 6).lines == ("TOUCH", "DOWN!")
    slam = RunsScored(**common, runs=4, home_run=True)
    assert celebration_for(slam, game, T0, 6).lines == ("GRAND", "SLAM!")
    single = celebration_for(RunsScored(**common, runs=1, home_run=False), game, T0, 6)
    assert single.duration == 3.0
    assert not goal.active(T0 + timedelta(seconds=6))


async def test_controller_celebrates_only_current_game_and_skips_duplicate_frames() -> None:
    clock = ManualClock(T0)
    sink = SimulatorSink()
    writes: list[bytes] = []
    sink.add_listener(writes.append)
    controller = DisplayController(sink, clock, lambda: SETTINGS, lambda: 100, lambda: 4.0)
    game = make_game(home_score=1, away_score=0)
    controller.set_view(view_of(game))
    await controller.tick()
    await controller.tick()
    assert len(writes) == 1  # unchanged frame is not re-sent

    common = dict(sport=game.sport, at=T0, side=Side.HOME, confirmed=True)
    controller.on_event(GoalScored(game_id="other-game", **common))
    await controller.tick()
    assert len(writes) == 1
    controller.on_event(GoalScored(game_id=game.id, **common))
    await controller.tick()
    assert len(writes) == 2  # celebration frame
    clock.advance(5)
    await controller.tick()
    normal = render_view(view_of(game), clock.now(), SETTINGS).to_bytes()
    assert writes[-1] == normal


def test_brightness_scales_output() -> None:
    clock = ManualClock(T0)
    full = DisplayController(SimulatorSink(), clock, lambda: SETTINGS, lambda: 100, lambda: 1)
    half = DisplayController(SimulatorSink(), clock, lambda: SETTINGS, lambda: 50, lambda: 1)
    view = view_of(make_game(home_score=2, away_score=3))
    full.set_view(view)
    half.set_view(view)
    a, b = full.compose(), half.compose()
    x, y = a.lit_pixels()[0]
    assert b.get(x, y) == tuple(v // 2 for v in a.get(x, y))
