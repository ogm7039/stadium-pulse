"""Fan-out of live updates to connected browsers, without slow clients blocking."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

Message = bytes | dict[str, Any]


class Hub:
    def __init__(self, queue_size: int = 32) -> None:
        self._queues: set[asyncio.Queue[Message]] = set()
        self._queue_size = queue_size

    @property
    def client_count(self) -> int:
        return len(self._queues)

    def connect(self) -> tuple[asyncio.Queue[Message], Callable[[], None]]:
        queue: asyncio.Queue[Message] = asyncio.Queue(self._queue_size)
        self._queues.add(queue)
        return queue, lambda: self._queues.discard(queue)

    def publish(self, message: Message) -> None:
        for queue in list(self._queues):
            if queue.full():
                # Drop the oldest message: a lagging client gets newer state sooner.
                queue.get_nowait()
            queue.put_nowait(message)
