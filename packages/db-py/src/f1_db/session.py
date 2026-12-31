import asyncio
import ssl
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import asyncpg  # type: ignore[import-untyped]
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

CONNECT_ATTEMPTS = 3
CONNECT_TIMEOUT_S = 10.0
COMMAND_TIMEOUT_S = 60.0
RECYCLE_S = 240  # below the 5 idle minutes after which free Postgres hosts suspend


def connection_options(raw: str) -> tuple[URL, dict[str, Any]]:
    """A provider's connection string as asyncpg wants it.

    Accepts postgres:// and postgresql://, and turns libpq's `sslmode` into asyncpg's `ssl`:
    `require` encrypts, `verify-full` also checks the certificate and host name. A host that is a
    transaction pooler (Neon's `-pooler` hosts, Supabase's port 6543, or `?pooler=true`) hands each
    transaction to a different server connection, so prepared statements are not reused there."""
    url = make_url(raw)
    query = dict(url.query)
    args: dict[str, Any] = {"timeout": CONNECT_TIMEOUT_S, "command_timeout": COMMAND_TIMEOUT_S}
    query.pop("channel_binding", None)  # libpq only
    mode = query.pop("sslmode", None)
    if mode in ("verify-ca", "verify-full"):
        args["ssl"] = ssl.create_default_context()
    elif mode is not None:
        args["ssl"] = mode
    flagged = query.pop("pooler", "") == "true"
    if flagged or "-pooler." in (url.host or "") or url.port == 6543:
        args["statement_cache_size"] = 0
        args["prepared_statement_cache_size"] = 0
        args["prepared_statement_name_func"] = lambda: f"__asyncpg_{uuid.uuid4()}__"
    return url.set(drivername="postgresql+asyncpg", query=query), args


async def connect_with_retry(
    connect: Callable[..., Awaitable[Any]], *args: Any, base_delay: float = 0.25, **kwargs: Any
) -> Any:
    """A suspended database refuses the first connection or two while it wakes. Wrong passwords and
    missing databases are not retried."""
    for attempt in range(1, CONNECT_ATTEMPTS + 1):
        try:
            return await connect(*args, **kwargs)
        except (OSError, TimeoutError, asyncpg.CannotConnectNowError):
            if attempt == CONNECT_ATTEMPTS:
                raise
            await asyncio.sleep(base_delay * 2 ** (attempt - 1))
    raise AssertionError("unreachable")


def make_engine(url: str, *, pool_size: int = 10, max_overflow: int = 10) -> AsyncEngine:
    target, args = connection_options(url)

    async def connect(*a: Any, **kw: Any) -> Any:
        return await connect_with_retry(asyncpg.connect, *a, **kw)

    return create_async_engine(
        target,
        pool_pre_ping=True,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_recycle=RECYCLE_S,
        connect_args={**args, "async_creator_fn": connect},
    )


def make_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)
