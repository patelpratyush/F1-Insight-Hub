import logging
from collections.abc import AsyncIterator
from types import SimpleNamespace

import pytest
from asgi_lifespan import LifespanManager
from f1_api import http_cache
from f1_api.config import Settings
from f1_api.http_cache import shared_json
from f1_api.main import create_app
from fastapi import FastAPI, Query, Request, Response
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis
from seed import YEAR, seed_season


def _app(redis: Redis, ttl: int = 30) -> tuple[FastAPI, list[str]]:
    app = FastAPI()
    app.state.redis = redis
    app.state.settings = SimpleNamespace(response_cache_ttl=ttl)
    loads: list[str] = []

    @app.get("/things/{ref}")
    async def things(request: Request, ref: str, a: int = 0, b: str = Query("")) -> Response:
        async def load() -> dict[str, object]:
            loads.append(ref)
            return {"ref": ref, "a": a, "b": b, "n": len(loads)}

        return await shared_json(request, load)

    return app, loads


@pytest.fixture(autouse=True)
def _clear_local() -> None:
    http_cache._local.clear()


@pytest.fixture
async def redis(redis_url: str) -> AsyncIterator[Redis]:
    r = Redis.from_url(redis_url, decode_responses=True)
    await r.flushdb()
    yield r
    await r.aclose()


async def test_hit_serves_stored_body_without_loading(redis: Redis) -> None:
    app, loads = _app(redis)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        first = await c.get("/things/x?a=1")
        second = await c.get("/things/x?a=1")
    assert loads == ["x"]
    assert first.content == second.content and first.json()["n"] == 1
    assert first.headers["etag"] == second.headers["etag"]
    assert second.headers["cache-control"] == "public, max-age=60, stale-while-revalidate=300"
    assert 0 < await redis.ttl(next(iter(await redis.keys("rc:*")))) <= 30


async def test_key_includes_path_and_query_params_sorted(redis: Redis) -> None:
    app, loads = _app(redis)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        await c.get("/things/x?a=1&b=z")
        await c.get("/things/x?b=z&a=1")  # same params, other order: hit
        await c.get("/things/x?a=2&b=z")  # other value: miss
        await c.get("/things/y?a=1&b=z")  # other path param: miss
        await c.get("/things/x?a=1&b=z&junk=1")  # undeclared param cannot mint a key: hit
    assert loads == ["x", "x", "y"]


async def test_304_on_hit(redis: Redis) -> None:
    app, loads = _app(redis)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        etag = (await c.get("/things/x")).headers["etag"]
        again = await c.get("/things/x", headers={"If-None-Match": etag})
    assert again.status_code == 304 and again.content == b"" and again.headers["etag"] == etag
    assert loads == ["x"]


async def test_fails_open_when_redis_errors(caplog: pytest.LogCaptureFixture) -> None:
    dead = Redis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=0.2)
    app, loads = _app(dead)
    with caplog.at_level(logging.WARNING, logger="f1_api.http_cache"):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            codes = [(await c.get("/things/x")).status_code for _ in range(2)]
            http_cache._local.clear()
            codes.append((await c.get("/things/x")).status_code)
    assert codes == [200, 200, 200] and loads == ["x", "x"]  # 2nd served by the local copy
    assert any("failing open" in r.getMessage() for r in caplog.records)


async def test_expired_entry_reloads(redis: Redis) -> None:
    app, _ = _app(redis)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        await c.get("/things/x")
        await redis.delete(*await redis.keys("rc:*"))  # what TTL expiry does
        assert (await c.get("/things/x")).json()["n"] == 1  # local copy still fresh
        http_cache._local.clear()  # ...until its 2 s run out
        assert (await c.get("/things/x")).json()["n"] == 2


async def test_local_copy_expires_and_is_bounded(
    redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, loads = _app(redis)
    now = [1000.0]
    monkeypatch.setattr(http_cache, "monotonic", lambda: now[0])
    monkeypatch.setattr(http_cache, "LOCAL_MAX", 2)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        for ref in "abc":
            await c.get(f"/things/{ref}")
        assert len(http_cache._local) == 2
        await redis.flushdb()
        await c.get("/things/c")  # fresh local copy
        now[0] += http_cache.LOCAL_TTL + 0.1
        await c.get("/things/c")  # stale local copy, Redis empty: reload
    assert loads == ["a", "b", "c", "c"]


async def test_ttl_zero_disables_cache(redis: Redis) -> None:
    app, loads = _app(redis, ttl=0)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        await c.get("/things/x")
        await c.get("/things/x")
    assert loads == ["x", "x"] and await redis.keys("rc:*") == []


async def test_public_routes_use_the_cache(pg_url: str, settings: Settings, redis: Redis) -> None:
    await seed_season(pg_url)
    app = create_app(settings.model_copy(update={"response_cache_ttl": 30}))
    paths = [
        f"/v1/calendar?season={YEAR}",
        f"/v1/standings/drivers?season={YEAR}",
        f"/v1/standings/constructors?season={YEAR}",
        f"/v1/races/{YEAR}/1",
        "/v1/news?limit=5",
    ]
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c,
    ):
        first = [await c.get(p) for p in paths]
        second = [await c.get(p) for p in paths]
        missing = await c.get(f"/v1/races/{YEAR}/99")
    assert [r.status_code for r in first] == [200] * 5 and missing.status_code == 404
    assert [r.content for r in first] == [r.content for r in second]
    assert len(await redis.keys("rc:*")) == 5  # one per route; the 404 is not stored
