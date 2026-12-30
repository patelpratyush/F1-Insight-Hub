"""Stand-in for Redis inside one process, used when REDIS_URL is empty (serverless, no Redis).

Holds only what may be lost or differ between instances: short-lived response bodies, rate-limit
counters, in-flight locks and the AI budget. Limits are therefore per instance. Live timing needs
the real thing and answers 503 without it."""

from collections import OrderedDict
from collections.abc import Callable
from time import monotonic

MAX_KEYS = 10_000


class LocalRedis:
    def __init__(self, clock: Callable[[], float] = monotonic, max_keys: int = MAX_KEYS) -> None:
        self._clock, self._max = clock, max_keys
        self._items: OrderedDict[str, tuple[str, float | None]] = OrderedDict()

    def _peek(self, key: str) -> str | None:
        item = self._items.get(key)
        if item is None:
            return None
        value, expires = item
        if expires is not None and expires <= self._clock():
            del self._items[key]
            return None
        return value

    def _put(self, key: str, value: str, expires: float | None) -> None:
        self._items[key] = (value, expires)
        self._items.move_to_end(key)
        while len(self._items) > self._max:
            self._items.popitem(last=False)

    async def get(self, key: str) -> str | None:
        return self._peek(key)

    async def set(
        self, key: str, value: str, *, ex: int | None = None, nx: bool = False
    ) -> bool | None:
        if nx and self._peek(key) is not None:
            return None
        self._put(key, value, None if ex is None else self._clock() + ex)
        return True

    async def incr(self, key: str) -> int:
        count = int(self._peek(key) or 0) + 1
        expires = self._items[key][1] if key in self._items else None
        self._put(key, str(count), expires)
        return count

    async def expire(self, key: str, seconds: int) -> bool:
        value = self._peek(key)
        if value is None:
            return False
        self._items[key] = (value, self._clock() + seconds)
        return True

    async def delete(self, key: str) -> int:
        return 0 if self._items.pop(key, None) is None else 1

    async def ping(self) -> bool:
        return True

    async def aclose(self) -> None:
        self._items.clear()
