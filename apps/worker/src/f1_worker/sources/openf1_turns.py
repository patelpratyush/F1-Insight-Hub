"""One queue for everything a process asks OpenF1, so that its limits hold across jobs and retries.

Without an account OpenF1 allows 3 requests a second and 30 a minute."""

import asyncio
import time
from collections import deque
from collections.abc import Awaitable, Callable

import httpx

GAP_S = 0.4
PER_MINUTE = 28
MINUTE_S = 61.0
ATTEMPTS = 4


class Turns:
    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._clock, self._sleep = clock, sleep
        self._taken: deque[float] = deque(maxlen=PER_MINUTE)
        self._not_before = 0.0

    async def _wait(self) -> None:
        now = self._clock()
        at = max(now, self._not_before)
        if self._taken:
            at = max(at, self._taken[-1] + GAP_S)
        if len(self._taken) == PER_MINUTE:
            at = max(at, self._taken[0] + MINUTE_S)
        self._taken.append(at)  # before sleeping, so that two at once don't get the same turn
        if at > now:
            await self._sleep(at - now)

    async def ask(self, send: Callable[[], Awaitable[httpx.Response]]) -> httpx.Response:
        """Sends it when it is its turn. If OpenF1 still says that it is too much, everything waits
        for as long as it asks, and this is sent again."""
        for _ in range(ATTEMPTS - 1):
            await self._wait()
            resp = await send()
            if resp.status_code != 429:
                return resp
            pause = float(resp.headers.get("retry-after", 10))
            self._not_before = self._clock() + pause
        await self._wait()
        return await send()
