from __future__ import annotations

from stadium_pulse.core.event_bus import EventBus
from stadium_pulse.core.events import Event, GameStarted
from stadium_pulse.models import Sport
from tests.helpers import T0


def _event(n: int = 0) -> GameStarted:
    return GameStarted(game_id=f"g{n}", sport=Sport.NHL, at=T0)


async def test_failing_handler_does_not_block_others() -> None:
    bus = EventBus()
    seen: list[Event] = []

    def broken(_: Event) -> None:
        raise RuntimeError("boom")

    async def good(event: Event) -> None:
        seen.append(event)

    bus.subscribe(broken)
    bus.subscribe(good)
    await bus.publish(_event())
    assert seen == [_event()]


async def test_unsubscribe_and_history_bound() -> None:
    bus = EventBus(history=3)
    seen: list[Event] = []
    unsubscribe = bus.subscribe(seen.append)
    await bus.publish(_event(1))
    unsubscribe()
    for n in range(2, 6):
        await bus.publish(_event(n))
    assert len(seen) == 1
    assert [e.game_id for e in bus.recent()] == ["g3", "g4", "g5"]
