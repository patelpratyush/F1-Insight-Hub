"""What readers get while the database or the file storage is out of reach."""

import asyncio
import contextlib
import socket
import time
from collections.abc import AsyncIterator

import asyncpg  # type: ignore[import-untyped]
import pytest
from asgi_lifespan import LifespanManager
from f1_api.config import Settings
from f1_api.main import create_app
from f1_db.storage import ObjectStore, StoreUnavailableError
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy.exc import DBAPIError, IntegrityError

SECRET = "hunter2-database-password"  # noqa: S105


def assert_passes(resp: Response) -> None:
    """Says so and when to come back, is kept by no cache, and tells nothing internal."""
    assert resp.status_code == 503
    assert resp.headers["content-type"].startswith("application/problem+json")
    assert int(resp.headers["retry-after"]) > 0
    assert resp.headers["cache-control"] == "no-store"
    assert resp.json()["title"] == "Temporarily unavailable"
    assert SECRET not in resp.text and "127.0.0.1" not in resp.text


@pytest.fixture
async def no_database() -> AsyncIterator[AsyncClient]:
    cfg = Settings(
        environment="test",
        database_url=f"postgresql+asyncpg://f1:{SECRET}@127.0.0.1:1/f1",
        redis_url="",
        auth_issuer="http://auth.test",
        auth_jwks_url="http://auth.test/jwks",
        cors_origins=["http://localhost:3000"],
    )
    app = create_app(cfg)
    async with (
        LifespanManager(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
        ) as c,
    ):
        yield c


@pytest.mark.parametrize(
    "path", ["/v1/calendar?season=2026", "/v1/telemetry/sessions", "/v1/predictions/2026/1"]
)
async def test_without_a_database_reads_say_try_again(no_database: AsyncClient, path: str) -> None:
    started = time.monotonic()
    assert_passes(await no_database.get(path))
    assert time.monotonic() - started < 5  # the site waits 8 s


async def test_an_outage_doesnt_hide_that_someone_isnt_signed_in(no_database: AsyncClient) -> None:
    assert (await no_database.get("/v1/favorites")).status_code == 401


async def test_the_browser_may_read_when_to_come_back(no_database: AsyncClient) -> None:
    resp = await no_database.get("/v1/calendar", headers={"Origin": "http://localhost:3000"})
    assert resp.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "Retry-After" in resp.headers["access-control-expose-headers"]


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (DBAPIError("select 1", {}, Exception("lost"), connection_invalidated=True), 503),
        (DBAPIError("select 1", {}, asyncpg.TooManyConnectionsError("full")), 503),
        (DBAPIError("select 1", {}, asyncpg.AdminShutdownError("stopping")), 503),
        (asyncpg.CannotConnectNowError("starting"), 503),
        (ConnectionRefusedError(), 503),
        (TimeoutError(), 503),
        (StoreUnavailableError("storage answered 500"), 503),
        # Mistakes of ours stay errors, so they are noticed.
        (DBAPIError("selec", {}, asyncpg.PostgresSyntaxError("typo")), 500),
        (IntegrityError("insert", {}, asyncpg.UniqueViolationError("twice")), 500),
        (FileNotFoundError("model.json"), 500),
        (ValueError("bug"), 500),
    ],
)
async def test_outages_and_bugs_are_told_apart(
    settings: Settings, error: Exception, status: int
) -> None:
    app = create_app(settings)

    @app.get("/boom")
    async def boom() -> None:
        raise error

    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
    ) as c:
        resp = await c.get("/boom")
    assert resp.status_code == status
    assert ("retry-after" in resp.headers) is (status == 503)


def _store(port: int) -> ObjectStore:
    return ObjectStore(
        f"http://127.0.0.1:{port}", "k", "s", "b", connect_timeout=0.3, read_timeout=0.3, attempts=2
    )


async def _answer(reply: bytes | None) -> tuple[asyncio.Server, int]:
    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        with contextlib.suppress(ConnectionError, asyncio.IncompleteReadError):
            await reader.readuntil(b"\r\n\r\n")
            if reply is None:
                await asyncio.sleep(5)  # says nothing
            else:
                writer.write(reply)
                await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1]


async def test_storage_that_isnt_there() -> None:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with pytest.raises(StoreUnavailableError):
        await _store(port).aget_bytes("x")


@pytest.mark.parametrize(
    "reply",
    [
        None,
        b"HTTP/1.1 503 Slow Down\r\nContent-Length: 0\r\nConnection: close\r\n\r\n",
        b"HTTP/1.1 200 OK\r\nContent-Length: 100\r\nConnection: close\r\n\r\nhalf",
    ],
    ids=["silent", "overloaded", "cut off"],
)
async def test_storage_that_fails(reply: bytes | None) -> None:
    server, port = await _answer(reply)
    try:
        started = time.monotonic()
        with pytest.raises(StoreUnavailableError):
            await _store(port).aget_bytes("x")
        assert time.monotonic() - started < 4
    finally:
        server.close()


async def test_a_missing_file_is_not_an_outage() -> None:
    body = b"<Error><Code>NoSuchKey</Code></Error>"
    head = f"HTTP/1.1 404 Not Found\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n"
    server, port = await _answer(head.encode() + body)
    try:
        with pytest.raises(KeyError):
            await _store(port).aget_bytes("x")
    finally:
        server.close()
