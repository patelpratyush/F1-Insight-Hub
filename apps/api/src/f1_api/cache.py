import asyncio
from collections import OrderedDict
from collections.abc import Awaitable, Callable


class AsyncLRU[T]:
    """LRU of futures: concurrent callers for the same key share one load."""

    def __init__(self, maxsize: int = 256) -> None:
        self.maxsize = maxsize
        self._items: OrderedDict[str, asyncio.Future[T]] = OrderedDict()

    def peek(self, key: str) -> T | None:
        """A finished, successful entry without waiting or loading; else None."""
        fut = self._items.get(key)
        if fut is None or not fut.done() or fut.cancelled() or fut.exception() is not None:
            return None
        self._items.move_to_end(key)
        return fut.result()

    async def get(self, key: str, load: Callable[[], Awaitable[T]]) -> T:
        fut = self._items.get(key)
        if fut is not None:
            self._items.move_to_end(key)
            return await asyncio.shield(fut)
        fut = asyncio.get_running_loop().create_future()
        self._items[key] = fut
        if len(self._items) > self.maxsize:
            self._items.popitem(last=False)
        try:
            fut.set_result(await load())
        except Exception as exc:
            self._items.pop(key, None)  # don't cache failures
            fut.set_exception(exc)
            fut.exception()  # mark retrieved so a lone failure isn't logged as unhandled
            raise
        return fut.result()
