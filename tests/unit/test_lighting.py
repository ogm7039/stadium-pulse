from __future__ import annotations

import pytest

from stadium_pulse.config import BaseballLightingConfig, FootballLightingConfig
from stadium_pulse.core.clock import ManualClock
from stadium_pulse.core.events import FieldGoalScored, GoalScored, RunsScored, TouchdownScored
from stadium_pulse.core.orchestrator import GameView
from stadium_pulse.display.framebuffer import BLACK, FIELD_GREEN, WHITE, YELLOW
from stadium_pulse.lighting.base import LightingController, LightingError, LightingFrame
from stadium_pulse.lighting.baseball import BaseballLighting
from stadium_pulse.lighting.football import FootballLighting
from stadium_pulse.lighting.hockey import HockeyLighting
from stadium_pulse.lighting.outputs import GpioLightingOutput, SimulatedLightingOutput
from stadium_pulse.models import DataHealth, Freshness, GameRef, GameStatus, Side, Sport
from tests.helpers import T0, make_game


def view(game) -> GameView:  # noqa: ANN001
    return GameView(ref=GameRef(sport=game.sport, game_id=game.id), reason=None, game=game,
                    health=DataHealth(freshness=Freshness.FRESH))


@pytest.fixture
def clock() -> ManualClock:
    return ManualClock(T0)


# -- hockey -----------------------------------------------------------------
def goal(game, side: Side = Side.AWAY, sport: Sport = Sport.NHL) -> GoalScored:  # noqa: ANN001
    return GoalScored(game_id=game.id, sport=sport, at=T0, side=side, confirmed=True)


def test_goal_lamp_lights_for_scoring_team_then_resets(clock: ManualClock) -> None:
    lights = HockeyLighting(clock, lambda: 10)
    game = make_game(home_score=0, away_score=1)
    lights.on_view(view(game))
    lights.on_event(goal(game, Side.AWAY))
    assert lights.frame(clock.now()).lamps == {"goal_home": False, "goal_away": True}
    clock.advance(9.9)
    assert lights.frame(clock.now()).lamps["goal_away"]
    clock.advance(0.2)
    assert not any(lights.frame(clock.now()).lamps.values())


def test_goal_lamp_ignores_other_games_and_sports(clock: ManualClock) -> None:
    lights = HockeyLighting(clock, lambda: 10)
    game = make_game()
    lights.on_view(view(game))
    other = make_game("other", away="NYR", home="MTL")
    lights.on_event(goal(other))
    nfl_like = GoalScored(game_id=game.id, sport=Sport.NFL, at=T0, side=Side.HOME, confirmed=True)
    lights.on_event(nfl_like)
    assert not any(lights.frame(clock.now()).lamps.values())


def test_second_goal_extends_rather_than_flickers(clock: ManualClock) -> None:
    lights = HockeyLighting(clock, lambda: 10)
    game = make_game()
    lights.on_view(view(game))
    lights.on_event(goal(game))
    clock.advance(8)
    lights.on_event(goal(game))
    clock.advance(8)
    assert lights.frame(clock.now()).lamps["goal_away"]


def test_switching_game_resets_lamps(clock: ManualClock) -> None:
    lights = HockeyLighting(clock, lambda: 10)
    lights.on_view(view(make_game()))
    lights.trigger("goal_home")
    lights.on_view(view(make_game("b", away="NYR", home="MTL")))
    assert not any(lights.frame(clock.now()).lamps.values())
    with pytest.raises(ValueError):
        lights.trigger("disco")


# -- football ---------------------------------------------------------------
def nfl(status: GameStatus = GameStatus.IN_PROGRESS, **details):  # noqa: ANN003,ANN201
    return make_game("f1", sport=Sport.NFL, status=status, home_score=0, away_score=0,
                     scoring_plays=(), details={"kind": "nfl", **details})


def football(clock: ManualClock, orientation: str = "possession") -> FootballLighting:
    return FootballLighting(clock, FootballLightingConfig(), 30, lambda: orientation)  # type: ignore[arg-type]


def test_strip_shows_ball_and_first_down(clock: ManualClock) -> None:
    lights = football(clock)
    lights.on_view(view(nfl(possession="away", ball_yards_from_home_goal=75, down=1,
                            yards_to_go=10)))
    strip = lights.frame(clock.now()).strips["field"]
    assert len(strip) == 102
    assert strip[26] == WHITE and strip[36] == YELLOW
    assert strip[50] == FIELD_GREEN
    assert strip[0] != BLACK and strip[101] != BLACK  # end zones in team colours


def test_fixed_orientation_moves_ball_the_other_way(clock: ManualClock) -> None:
    lights = football(clock, "fixed")
    lights.on_view(view(nfl(possession="away", ball_yards_from_home_goal=75, down=1,
                            yards_to_go=10)))
    strip = lights.frame(clock.now()).strips["field"]
    assert strip[76] == WHITE and strip[66] == YELLOW


def test_missing_spot_holds_last_known_then_clears(clock: ManualClock) -> None:
    lights = football(clock)
    lights.on_view(view(nfl(possession="home", ball_yards_from_home_goal=30)))
    lights.on_view(view(nfl(possession="home")))
    assert WHITE in lights.frame(clock.now()).strips["field"]
    clock.advance(31)
    assert WHITE not in lights.frame(clock.now()).strips["field"]


def test_strip_dark_when_not_live(clock: ManualClock) -> None:
    lights = football(clock)
    lights.on_view(view(nfl(GameStatus.FINAL, ball_yards_from_home_goal=30)))
    assert set(lights.frame(clock.now()).strips["field"]) == {BLACK}


def test_touchdown_and_field_goal_celebrations(clock: ManualClock) -> None:
    lights = football(clock)
    game = nfl(possession="home", ball_yards_from_home_goal=30)
    lights.on_view(view(game))
    base = lights.frame(clock.now())
    lights.on_event(TouchdownScored(game_id=game.id, sport=Sport.NFL, at=T0, side=Side.HOME,
                                    confirmed=True))
    assert lights.frame(clock.now()) != base
    clock.advance(9)
    assert lights.frame(clock.now()) == base
    lights.on_event(FieldGoalScored(game_id=game.id, sport=Sport.NFL, at=T0, side=Side.AWAY,
                                    confirmed=False))
    assert lights.frame(clock.now()) != base


# -- baseball ---------------------------------------------------------------
def mlb(bases: dict | None, status: GameStatus = GameStatus.IN_PROGRESS, **details):  # noqa: ANN003,ANN201
    return make_game("b1", sport=Sport.MLB, status=status, home_score=0, away_score=0,
                     scoring_plays=(), details={"kind": "mlb", "bases": bases, **details})


def baseball(clock: ManualClock) -> BaseballLighting:
    return BaseballLighting(clock, BaseballLightingConfig(home_run_strip_leds=10), 30)


def lamps(lights: BaseballLighting, clock: ManualClock) -> tuple[bool, bool, bool]:
    f = lights.frame(clock.now()).lamps
    return f["base_first"], f["base_second"], f["base_third"]


def test_base_lamps_follow_runners(clock: ManualClock) -> None:
    lights = baseball(clock)
    lights.on_view(view(mlb({"first": True, "second": False, "third": True})))
    assert lamps(lights, clock) == (True, False, True)
    lights.on_view(view(mlb({"first": False, "second": True, "third": False})))
    assert lamps(lights, clock) == (False, True, False)


def test_missing_bases_hold_then_go_dark(clock: ManualClock) -> None:
    lights = baseball(clock)
    lights.on_view(view(mlb({"first": True, "second": False, "third": False})))
    lights.on_view(view(mlb(None)))
    assert lamps(lights, clock) == (True, False, False)
    clock.advance(31)
    assert lamps(lights, clock) == (False, False, False)


def test_end_of_half_clears_bases_even_without_base_data(clock: ManualClock) -> None:
    lights = baseball(clock)
    lights.on_view(view(mlb({"first": True, "second": True, "third": True})))
    lights.on_view(view(mlb(None, outs=3)))
    assert lamps(lights, clock) == (False, False, False)


def test_home_run_strip_only_for_home_runs(clock: ManualClock) -> None:
    lights = baseball(clock)
    game = mlb({"first": False, "second": False, "third": False})
    lights.on_view(view(game))
    common = dict(game_id=game.id, sport=Sport.MLB, at=T0, side=Side.HOME, confirmed=True)
    lights.on_event(RunsScored(**common, runs=1, home_run=False))
    assert set(lights.frame(clock.now()).strips["home_run"]) == {BLACK}
    lights.on_event(RunsScored(**common, runs=2, home_run=True))
    assert set(lights.frame(clock.now()).strips["home_run"]) != {BLACK}
    assert lights.effects() == ["home_run_home", "home_run_away"]


# -- controller / outputs ---------------------------------------------------
class FailingOutput:
    name = "broken"

    async def write(self, frame: LightingFrame) -> None:
        raise LightingError("controller unplugged")

    async def close(self) -> None:
        return None


async def test_controller_reports_errors_and_skips_unchanged(clock: ManualClock) -> None:
    out = SimulatedLightingOutput()
    writes: list[LightingFrame] = []
    out.add_listener(writes.append)
    controller = LightingController(HockeyLighting(clock, lambda: 5), out, clock)
    await controller.tick()
    await controller.tick()
    assert len(writes) == 1
    controller.director.trigger("goal_home")
    await controller.tick()
    assert writes[-1].lamps["goal_home"]

    broken = LightingController(HockeyLighting(clock, lambda: 5), FailingOutput(), clock)
    await broken.tick()  # must not raise
    assert broken.last_error == "controller unplugged"


def test_unimplemented_hardware_says_so() -> None:
    with pytest.raises(LightingError, match="not implemented"):
        GpioLightingOutput()
