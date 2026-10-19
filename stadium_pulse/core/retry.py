from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import TypeVar

from stadium_pulse.providers.base import ProviderUnavailableError

log = logging.getLogger(__name__)

T = TypeVar("T")
Sleep = Callable[[float], Awaitable[None]]


async def call_with_retry(
    fn: Callable[[], Awaitable[T]],
    *,
    what: str,
    timeout: float,
    retries: int,
    base_delay: float = 1.0,
    sleep: Sleep = asyncio.sleep,
) -> T:
    """Call ``fn`` with a timeout, retrying transient failures with backoff.

    Only transient errors (timeouts, ``ProviderUnavailableError``) are retried.
    Data/parse errors and "not found" fail immediately; retrying won't help.
    """
    attempt = 0
    while True:
        try:
            return await asyncio.wait_for(fn(), timeout)
        except (TimeoutError, ProviderUnavailableError) as exc:
            if attempt >= retries:
                if isinstance(exc, TimeoutError):
                    raise ProviderUnavailableError(f"{what}: timed out after {timeout}s") from exc
                raise
            delay = base_delay * 2**attempt
            log.warning("%s failed (%s); retry %d/%d in %.1fs", what, exc or "timeout",
                        attempt + 1, retries, delay)
            attempt += 1
            await sleep(delay)
