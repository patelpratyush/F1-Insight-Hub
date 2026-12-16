import logging
from types import SimpleNamespace

import pytest
from f1_api.errors import install_error_handlers
from f1_api.middleware import rate_limit as rate_limit_module
from f1_api.middleware.rate_limit import rate_limit
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis


def _app(redis: Redis, trusted_proxy_hops: int = 0, internal_proxy_secret: str = "") -> FastAPI:
    app = FastAPI()
    app.state.redis = redis
    app.state.trusted_proxy_hops = trusted_proxy_hops
    app.state.internal_proxy_secret = internal_proxy_secret
    install_error_handlers(app)

    @app.get("/limited", dependencies=[Depends(rate_limit(3, 60))])
    async def limited() -> dict[str, str]:
        return {"ok": "yes"}

    @app.get("/items/{item_id}", dependencies=[Depends(rate_limit(3, 60))])
    async def item(item_id: str) -> dict[str, str]:
        return {"id": item_id}

    return app


async def test_blocks_after_limit(redis_url: str) -> None:
    redis = Redis.from_url(redis_url, decode_responses=True)
    await redis.flushdb()
    async with AsyncClient(transport=ASGITransport(app=_app(redis)), base_url="http://t") as c:
        codes = [(await c.get("/limited")).status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]
    await redis.aclose()


async def test_retry_after_header_present(redis_url: str) -> None:
    redis = Redis.from_url(redis_url, decode_responses=True)
    await redis.flushdb()
    async with AsyncClient(transport=ASGITransport(app=_app(redis)), base_url="http://t") as c:
        for _ in range(3):
            await c.get("/limited")
        resp = await c.get("/limited")
    assert resp.status_code == 429
    assert int(resp.headers["retry-after"]) > 0
    await redis.aclose()


async def test_fails_open_when_redis_down(caplog: pytest.LogCaptureFixture) -> None:
    dead = Redis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=0.2)
    with caplog.at_level(logging.WARNING, logger="f1_api.middleware.rate_limit"):
        async with AsyncClient(transport=ASGITransport(app=_app(dead)), base_url="http://t") as c:
            resp = await c.get("/limited")
    assert resp.status_code == 200
    assert any("failing open" in r.getMessage() for r in caplog.records)


async def test_spoofed_forwarded_for_cannot_evade_limit_behind_proxy(redis_url: str) -> None:
    """Behind one proxy, only the hop the proxy appended (rightmost) identifies the client."""
    redis = Redis.from_url(redis_url, decode_responses=True)
    await redis.flushdb()
    app = _app(redis, trusted_proxy_hops=1)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        codes = [
            (
                await c.get("/limited", headers={"X-Forwarded-For": f"10.0.0.{i}, 203.0.113.7"})
            ).status_code
            for i in range(5)
        ]
    assert codes == [200, 200, 200, 429, 429]
    await redis.aclose()


async def test_forwarded_for_ignored_without_trusted_proxy(redis_url: str) -> None:
    redis = Redis.from_url(redis_url, decode_responses=True)
    await redis.flushdb()
    async with AsyncClient(transport=ASGITransport(app=_app(redis)), base_url="http://t") as c:
        codes = [
            (await c.get("/limited", headers={"X-Forwarded-For": f"10.0.0.{i}"})).status_code
            for i in range(5)
        ]
    assert codes == [200, 200, 200, 429, 429]
    await redis.aclose()


async def test_distinct_real_clients_get_separate_buckets(redis_url: str) -> None:
    redis = Redis.from_url(redis_url, decode_responses=True)
    await redis.flushdb()
    app = _app(redis, trusted_proxy_hops=1)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        for _ in range(3):
            await c.get("/limited", headers={"X-Forwarded-For": "203.0.113.7"})
        other = await c.get("/limited", headers={"X-Forwarded-For": "198.51.100.9"})
    assert other.status_code == 200
    await redis.aclose()


async def test_path_params_share_one_bucket_per_route(
    redis_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Distinct concrete URLs of one route must not each get a fresh bucket (limit bypass)."""
    monkeypatch.setattr(rate_limit_module, "time", SimpleNamespace(time=lambda: 1_000_020.0))
    redis = Redis.from_url(redis_url, decode_responses=True)
    await redis.flushdb()
    async with AsyncClient(transport=ASGITransport(app=_app(redis)), base_url="http://t") as c:
        codes = [(await c.get(f"/items/{i}")).status_code for i in range(5)]
        other_route = await c.get("/limited")
    assert codes == [200, 200, 200, 429, 429]
    assert other_route.status_code == 200


async def test_user_rate_limit_is_per_user_and_requires_auth(redis_url: str) -> None:
    from typing import Annotated

    from auth_fixtures import headers_for, trusting_verifier
    from f1_api.auth.jwt import Principal
    from f1_api.middleware.rate_limit import user_rate_limit

    redis = Redis.from_url(redis_url, decode_responses=True)
    await redis.flushdb()
    app = _app(redis)
    app.state.verifier = trusting_verifier()

    @app.post("/write/{item}")
    async def write(item: str, p: Annotated[Principal, Depends(user_rate_limit(2, 60))]) -> str:
        return p.user_id

    alice, bob = headers_for("alice"), headers_for("bob")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        assert (await c.post("/write/1")).status_code == 401
        # Varying the path parameter does not reset the bucket: it is keyed by route template.
        codes = [(await c.post(f"/write/{i}", headers=alice)).status_code for i in range(3)]
        other = await c.post("/write/1", headers=bob)
    assert codes == [200, 200, 429]
    assert other.status_code == 200 and other.json() == "bob"
    await redis.aclose()


SECRET = "s3cret"  # noqa: S105 - test value


async def _codes(redis_url: str, secret: str, headers: dict[str, str]) -> list[int]:
    """Five calls from one socket address; each claims a different client IP via headers."""
    redis = Redis.from_url(redis_url, decode_responses=True)
    await redis.flushdb()
    app = _app(redis, internal_proxy_secret=secret)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        codes = [
            (
                await c.get("/limited", headers={**headers, "X-F1-Client-IP": f"203.0.113.{i}"})
            ).status_code
            for i in range(5)
        ]
    await redis.aclose()
    return codes


async def test_client_ip_header_ignored_when_secret_off(redis_url: str) -> None:
    codes = await _codes(redis_url, "", {"X-F1-Proxy-Secret": ""})
    assert codes == [200, 200, 200, 429, 429]


async def test_client_ip_header_ignored_with_wrong_secret(redis_url: str) -> None:
    codes = await _codes(redis_url, SECRET, {"X-F1-Proxy-Secret": "guess"})
    assert codes == [200, 200, 200, 429, 429]


async def test_client_ip_header_used_with_right_secret(redis_url: str) -> None:
    codes = await _codes(redis_url, SECRET, {"X-F1-Proxy-Secret": SECRET})
    assert codes == [200] * 5


async def test_invalid_client_ip_header_ignored(redis_url: str) -> None:
    redis = Redis.from_url(redis_url, decode_responses=True)
    await redis.flushdb()
    app = _app(redis, internal_proxy_secret=SECRET)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        codes = [
            (
                await c.get(
                    "/limited",
                    headers={"X-F1-Proxy-Secret": SECRET, "X-F1-Client-IP": f"not-an-ip-{i}"},
                )
            ).status_code
            for i in range(5)
        ]
    assert codes == [200, 200, 200, 429, 429]
    await redis.aclose()
