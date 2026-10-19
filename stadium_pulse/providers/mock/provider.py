"""Deterministic, controllable mock provider used in simulation mode and tests."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime

from stadium_pulse.core.clock import Clock
from stadium_pulse.models import DataSource, Game, GameStatus, Sport
from stadium_pulse.providers.base import GameNotFoundError, ProviderUnavailableError

ScenarioFactory = Callable[[datetime], list[Game]]


@dataclass
class _MockGame:
    frames: list[Game]
    index: int = 0

    @property
    def current(self) -> Game:
        return self.frames[self.index]


@dataclass(frozen=True)
class SimStep:
    game_id: str
    step: int
    total_steps: int
    label: str | None


class MockProvider:
    """Serves pre-scripted game timelines ("scenarios").

    Each scenario is a list of complete snapshots. ``advance`` moves a game to
    its next snapshot; nothing changes on its own, so behaviour is
    deterministic. ``set_outage`` simulates a network failure.
    """

    source = DataSource.SIMULATED

    def __init__(
        self,
        sport: Sport,
        scenarios: Sequence[ScenarioFactory],
        clock: Clock,
    ) -> None:
        self.sport = sport
        self._clock = clock
        base_time = clock.now()
        self._games: dict[str, _MockGame] = {}
        for factory in scenarios:
            frames = factory(base_time)
            if not frames:
                raise ValueError("scenario produced no frames")
            game_id = frames[0].id
            if any(f.id != game_id or f.sport != sport for f in frames):
                raise ValueError(f"scenario {game_id} has inconsistent frames")
            self._games[game_id] = _MockGame(frames)
        self.outage = False

    # -- GameProvider -----------------------------------------------------
    async def list_games(self) -> list[Game]:
        self._check_outage()
        return [self._stamp(g.current) for g in self._games.values()]

    async def get_game(self, game_id: str) -> Game:
        self._check_outage()
        return self._stamp(self._get(game_id).current)

    async def close(self) -> None:
        return None

    # -- Simulation controls ---------------------------------------------
    def advance(self, game_id: str) -> SimStep:
        game = self._get(game_id)
        if game.index < len(game.frames) - 1:
            game.index += 1
        return self.step_info(game_id)

    def advance_live_games(self) -> list[SimStep]:
        """Autoplay helper: step every game that is live or about to start."""
        stepped = []
        for game_id, game in self._games.items():
            if game.index < len(game.frames) - 1 and game.current.status is not GameStatus.FINAL:
                stepped.append(self.advance(game_id))
        return stepped

    def reset(self, game_id: str) -> SimStep:
        self._get(game_id).index = 0
        return self.step_info(game_id)

    def set_outage(self, enabled: bool) -> None:
        self.outage = enabled

    def step_info(self, game_id: str) -> SimStep:
        game = self._get(game_id)
        return SimStep(
            game_id=game_id,
            step=game.index,
            total_steps=len(game.frames),
            label=game.current.status_detail,
        )

    def game_ids(self) -> list[str]:
        return list(self._games)

    # -- internals --------------------------------------------------------
    def _get(self, game_id: str) -> _MockGame:
        try:
            return self._games[game_id]
        except KeyError as exc:
            raise GameNotFoundError(f"{self.sport}: no mock game {game_id!r}") from exc

    def _check_outage(self) -> None:
        if self.outage:
            raise ProviderUnavailableError(f"{self.sport}: simulated network outage")

    def _stamp(self, game: Game) -> Game:
        return game.model_copy(update={"fetched_at": self._clock.now()})
