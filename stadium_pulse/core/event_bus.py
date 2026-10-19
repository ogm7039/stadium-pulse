"""In-process async publish/subscribe for game events."""

from __future__ import annotations

import inspect
import logging
from collections import deque
from collections.abc import Awaitable, Callable

from stadium_pulse.core.events import Event

log = logging.getLogger(__name__)

Handler = Callable[[Event], Awaitable[None] | None]


class EventBus:
    """Delivers each event to every subscriber, in order.

    A failing subscriber is logged and skipped; it never prevents delivery to
    the others or crashes the publisher.
    """

    def __init__(self, history: int = 50) -> None:
        self._handlers: list[Handler] = []
        self._recent: deque[Event] = deque(maxlen=history)

    def subscribe(self, handler: Handler) -> Callable[[], None]:
        self._handlers.append(handler)
        return lambda: self._handlers.remove(handler)

    async def publish(self, event: Event) -> None:
        self._recent.append(event)
        log.info("event %s %s", event.type, event.model_dump_json(exclude={"type"}))
        for handler in list(self._handlers):
            try:
                result = handler(event)
                if inspect.isawaitable(result):
                    await result
            except Exception:
                log.exception("event handler %r failed on %s", handler, event.type)

    def recent(self) -> list[Event]:
        return list(self._recent)
