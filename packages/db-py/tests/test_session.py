import ssl
from typing import Any

import asyncpg  # type: ignore[import-untyped]
import pytest
from f1_db.session import connect_with_retry, connection_options, make_engine
from sqlalchemy import text


def test_provider_urls_become_asyncpg_urls() -> None:
    url, args = connection_options(
        "postgresql://u:p%40ss@ep-x-pooler.eu.neon.tech/f1?sslmode=require&channel_binding=require"
    )
    assert url.drivername == "postgresql+asyncpg" and url.password == "p@ss"  # noqa: S105
    assert dict(url.query) == {}  # asyncpg rejects libpq's own parameters
    assert args["ssl"] == "require"
    assert args["statement_cache_size"] == 0
    assert args["prepared_statement_name_func"]() != args["prepared_statement_name_func"]()


def test_verify_full_checks_the_certificate() -> None:
    _, args = connection_options("postgres://u:p@db.example.com/f1?sslmode=verify-full")
    assert isinstance(args["ssl"], ssl.SSLContext) and args["ssl"].check_hostname
    assert "statement_cache_size" not in args  # a direct connection keeps prepared statements


def test_plain_local_url_is_left_alone() -> None:
    url, args = connection_options("postgresql+asyncpg://f1:f1@localhost:5432/f1")
    assert "ssl" not in args and url.port == 5432


async def test_waking_database_is_retried_and_wrong_password_is_not() -> None:
    calls = 0

    async def waking(**_: Any) -> str:
        nonlocal calls
        calls += 1
        if calls < 3:
            raise ConnectionRefusedError
        return "connected"

    assert await connect_with_retry(waking, base_delay=0) == "connected"
    assert calls == 3

    async def denied(**_: Any) -> str:
        nonlocal calls
        calls += 1
        raise asyncpg.InvalidPasswordError

    calls = 0
    with pytest.raises(asyncpg.InvalidPasswordError):
        await connect_with_retry(denied, base_delay=0)
    assert calls == 1

    async def dead(**_: Any) -> str:
        raise TimeoutError

    with pytest.raises(TimeoutError):
        await connect_with_retry(dead, base_delay=0)


async def test_pooler_mode_runs_queries(database_url: str) -> None:
    engine = make_engine(f"{database_url}?pooler=true", pool_size=1, max_overflow=0)
    async with engine.connect() as c:
        for n in (1, 2):
            assert (await c.execute(text("select cast(:n as int)"), {"n": n})).scalar() == n
    await engine.dispose()
