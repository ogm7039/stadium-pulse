from __future__ import annotations

import pytest

from stadium_pulse.core.clock import ManualClock
from stadium_pulse.core.events import GoalScored, ScoreChanged
from stadium_pulse.core.orchestrator import GameView
from stadium_pulse.lighting.base import LightingController, LightingError, LightingFrame
from stadium_pulse.lighting.outputs import SimulatedLightingOutput, SpiLightingOutput
from stadium_pulse.lighting.score_light import (
    FLASH_SECONDS,
    HOLD_SECONDS,
    PATTERN_SECONDS,
    ScoreLight,
    lamp_on,
)
from stadium_pulse.models import DataHealth, Freshness, GameRef, Side, Sport
from tests.helpers import T0, make_game


def view(game) -> GameView:  # noqa: ANN001
    return GameView(ref=GameRef(sport=game.sport, game_id=game.id), reason=None, game=game,
                    health=DataHealth(freshness=Freshness.FRESH))


@pytest.fixture
def clock() -> ManualClock:
    return ManualClock(T0)


def score(game, home: tuple[int, int], away: tuple[int, int]) -> ScoreChanged:  # noqa: ANN001
    """home/away = (before, after)."""
    return ScoreChanged(game_id=game.id, sport=game.sport, at=T0,
                        previous_home=home[0], home_score=home[1],
                        previous_away=away[0], away_score=away[1])


def on(light: ScoreLight, clock: ManualClock) -> bool:
    return light.frame(clock.now()).lamps["score"]


# make_game's default teams are BOS @ TOR; BOS is a favorite in every sport here.
FAVS = {Sport.NHL: ["BOS"], Sport.NFL: ["BOS"], Sport.MLB: ["BOS"]}


def light_for(clock: ManualClock, favorites: dict | None = None) -> ScoreLight:
    return ScoreLight(clock, favorites=lambda: FAVS if favorites is None else favorites)


def watching(clock: ManualClock, sport: Sport = Sport.NHL,
             favorites: dict | None = None):  # noqa: ANN201
    light = light_for(clock, favorites)
    game = make_game(sport=sport, home_score=0, away_score=0)
    light.on_view(view(game))
    return light, game


# -- the pattern: FLASH FLASH FLASH, HOLD ~3 s, off -----------------------------------

def test_pattern_three_flashes_then_hold_then_off() -> None:
    f = FLASH_SECONDS
    samples = [lamp_on(f * i + f / 2) for i in range(6)]
    assert samples == [True, False, True, False, True, False]
    assert lamp_on(6 * f + 0.01) and lamp_on(6 * f + HOLD_SECONDS - 0.01)
    assert not lamp_on(PATTERN_SECONDS + 0.01)
    assert not lamp_on(-0.1)
    assert 4 <= PATTERN_SECONDS <= 6  # a short alert, not a show


# -- what makes it go off -------------------------------------------------------------

@pytest.mark.parametrize("sport", [Sport.NHL, Sport.NFL, Sport.MLB])
def test_any_score_increase_in_any_sport(clock: ManualClock, sport: Sport) -> None:
    light, game = watching(clock, sport)
    assert not on(light, clock)
    light.on_event(score(game, home=(0, 0), away=(0, 1)))
    assert on(light, clock)
    clock.advance(PATTERN_SECONDS + 0.1)
    assert not on(light, clock)


def test_either_team_scoring_counts(clock: ManualClock) -> None:
    light, game = watching(clock)
    light.on_event(score(game, home=(2, 3), away=(1, 1)))
    assert on(light, clock)


def test_only_games_with_a_favorite_team() -> None:
    clock = ManualClock(T0)
    favorites: dict = {Sport.NHL: ["NYR"], Sport.NFL: ["BOS"]}  # BOS only in football
    light, game = watching(clock, Sport.NHL, favorites=favorites)
    light.on_event(score(game, home=(0, 1), away=(0, 0)))
    assert not on(light, clock)  # BOS @ TOR hockey: nobody's favorite, shown quietly
    favorites[Sport.NHL] = ["tor"]  # a settings change applies straight away
    light.on_event(score(game, home=(1, 2), away=(0, 0)))
    assert on(light, clock)


def test_score_going_down_stays_dark(clock: ManualClock) -> None:
    # A goal called back: the screen shows the corrected score, no light.
    light, game = watching(clock)
    light.on_event(score(game, home=(2, 1), away=(1, 1)))
    assert not on(light, clock)


def test_only_the_game_on_screen(clock: ManualClock) -> None:
    light, game = watching(clock)
    other = make_game("other", home_score=0, away_score=0)
    light.on_event(score(other, home=(0, 1), away=(0, 0)))
    nfl_same_id = make_game(game.id, sport=Sport.NFL, home_score=0, away_score=0)
    light.on_event(score(nfl_same_id, home=(0, 7), away=(0, 0)))
    assert not on(light, clock)


def test_sport_specific_events_alone_do_not_trigger(clock: ManualClock) -> None:
    # The score change is what counts; a goal event always comes with one.
    light, game = watching(clock)
    light.on_event(GoalScored(game_id=game.id, sport=Sport.NHL, at=T0, side=Side.HOME,
                              confirmed=True))
    assert not on(light, clock)


def test_another_score_restarts_the_pattern(clock: ManualClock) -> None:
    light, game = watching(clock)
    light.on_event(score(game, home=(0, 6), away=(0, 0)))  # touchdown
    clock.advance(PATTERN_SECONDS - 0.5)
    light.on_event(score(game, home=(6, 7), away=(0, 0)))  # extra point
    clock.advance(1.0)
    assert lamp_on(1.0) == on(light, clock)
    clock.advance(PATTERN_SECONDS)
    assert not on(light, clock)


def test_switching_games_cancels_the_alert(clock: ManualClock) -> None:
    light, game = watching(clock)
    light.on_event(score(game, home=(0, 1), away=(0, 0)))
    light.on_view(view(make_game("next")))
    assert not on(light, clock)


def test_manual_test_button(clock: ManualClock) -> None:
    light = light_for(clock)
    assert light.effects() == ["score"]
    light.trigger("score")
    assert on(light, clock)
    light.reset()
    assert not on(light, clock)
    with pytest.raises(ValueError):
        light.trigger("goal_home")


# -- controller / outputs ---------------------------------------------------------------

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
    controller = LightingController(light_for(clock), out, clock)
    await controller.tick()
    await controller.tick()
    assert len(writes) == 1
    controller.director.trigger("score")
    await controller.tick()
    assert writes[-1].lamps["score"]

    broken = LightingController(light_for(clock), FailingOutput(), clock)
    await broken.tick()  # must not raise
    assert broken.last_error == "controller unplugged"


async def test_all_off(clock: ManualClock) -> None:
    out = SimulatedLightingOutput()
    controller = LightingController(light_for(clock), out, clock)
    controller.director.trigger("score")
    await controller.all_off()
    assert out.latest.lamps == {"score": False}


def test_unimplemented_hardware_says_so() -> None:
    with pytest.raises(LightingError, match="not implemented"):
        SpiLightingOutput()
