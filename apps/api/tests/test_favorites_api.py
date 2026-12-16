import asyncio
from collections.abc import Callable
from types import SimpleNamespace

import f1_api.middleware.rate_limit as rate_limit_mod
import pytest
from f1_db.models import Favorite
from f1_db.session import make_engine, make_session_factory
from httpx import AsyncClient
from redis.asyncio import Redis
from seed import YEAR, SeedIds, seed_season
from sqlalchemy import text

Headers = Callable[[str], dict[str, str]]


@pytest.fixture
async def seeded(pg_url: str) -> SeedIds:
    ids = await seed_season(pg_url)  # drivers steady/swapper/dnfer, teams alpha/beta, 3 races
    engine = make_engine(pg_url)
    async with make_session_factory(engine)() as s:
        await s.execute(text("truncate favorites"))
        await s.commit()
    await engine.dispose()
    return ids


async def refs(c: AsyncClient, h: dict[str, str]) -> list[tuple[str, str]]:
    r = await c.get("/v1/favorites", headers=h)
    assert r.status_code == 200
    return [(f["kind"], f["ref"]) for f in r.json()["items"]]


async def test_requires_auth(client: AsyncClient, seeded: SeedIds) -> None:
    assert (await client.get("/v1/favorites")).status_code == 401
    assert (await client.put("/v1/favorites/driver/steady")).status_code == 401


async def test_put_and_delete_are_idempotent(
    client: AsyncClient, user_headers: Headers, seeded: SeedIds
) -> None:
    h = user_headers("u1")
    for _ in range(2):
        assert (await client.put("/v1/favorites/driver/steady", headers=h)).status_code == 204
    assert (await client.put(f"/v1/favorites/race/{YEAR}-2", headers=h)).status_code == 204
    assert (await client.put("/v1/favorites/team/alpha", headers=h)).status_code == 204
    assert await refs(client, h) == [
        ("driver", "steady"),
        ("race", f"{YEAR}-2"),
        ("team", "alpha"),
    ]
    for _ in range(2):
        r = await client.delete("/v1/favorites/driver/steady", headers=h)
        assert r.status_code == 204
    assert await refs(client, h) == [("race", f"{YEAR}-2"), ("team", "alpha")]


@pytest.mark.parametrize(
    "path",
    ["driver/nobody", "team/nobody", f"race/{YEAR}-9", "race/abc", "race/1997-0x1"],
)
async def test_unknown_ref_is_404(
    client: AsyncClient, user_headers: Headers, seeded: SeedIds, path: str
) -> None:
    r = await client.put(f"/v1/favorites/{path}", headers=user_headers("u1"))
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/problem+json")


async def test_unknown_kind_is_422(
    client: AsyncClient, user_headers: Headers, seeded: SeedIds
) -> None:
    r = await client.put("/v1/favorites/circuit/x", headers=user_headers("u1"))
    assert r.status_code == 422


async def test_limit_of_100(
    client: AsyncClient, user_headers: Headers, seeded: SeedIds, pg_url: str
) -> None:
    engine = make_engine(pg_url)
    async with make_session_factory(engine)() as s:
        s.add_all(Favorite(user_id="u1", kind="driver", ref=f"x{i}") for i in range(100))
        await s.commit()
    await engine.dispose()
    h = user_headers("u1")
    assert (await client.put("/v1/favorites/driver/steady", headers=h)).status_code == 409
    # re-putting an existing favorite at the limit stays idempotent
    assert (await client.put("/v1/favorites/driver/x1", headers=h)).status_code == 204


async def test_users_cannot_see_each_others_favorites(
    client: AsyncClient, user_headers: Headers, seeded: SeedIds
) -> None:
    await client.put("/v1/favorites/driver/steady", headers=user_headers("u1"))
    assert await refs(client, user_headers("u2")) == []
    await client.delete("/v1/favorites/driver/steady", headers=user_headers("u2"))
    assert await refs(client, user_headers("u1")) == [("driver", "steady")]


async def test_import_skips_unknown_and_reports_counts(
    client: AsyncClient, user_headers: Headers, seeded: SeedIds
) -> None:
    h = user_headers("u1")
    await client.put("/v1/favorites/team/beta", headers=h)
    r = await client.post(
        "/v1/favorites/import",
        headers=h,
        json={
            "items": [
                {"kind": "driver", "ref": "steady"},
                {"kind": "driver", "ref": "steady"},
                {"kind": "team", "ref": "beta"},
                {"kind": "driver", "ref": "ghost"},
                {"kind": "race", "ref": f"{YEAR}-1"},
            ]
        },
    )
    assert r.status_code == 200
    assert r.json() == {
        "imported": 2,
        "already_present": 2,
        "skipped": [{"kind": "driver", "ref": "ghost", "reason": "unknown"}],
    }
    assert len(await refs(client, h)) == 3


async def test_import_respects_limit_and_max_items(
    client: AsyncClient, user_headers: Headers, seeded: SeedIds, pg_url: str
) -> None:
    engine = make_engine(pg_url)
    async with make_session_factory(engine)() as s:
        s.add_all(Favorite(user_id="u1", kind="driver", ref=f"x{i}") for i in range(99))
        await s.commit()
    await engine.dispose()
    h = user_headers("u1")
    r = await client.post(
        "/v1/favorites/import",
        headers=h,
        json={"items": [{"kind": "team", "ref": "alpha"}, {"kind": "team", "ref": "beta"}]},
    )
    assert r.json() == {
        "imported": 1,
        "already_present": 0,
        "skipped": [{"kind": "team", "ref": "beta", "reason": "limit"}],
    }
    too_many = {"items": [{"kind": "team", "ref": "alpha"}] * 101}
    assert (await client.post("/v1/favorites/import", headers=h, json=too_many)).status_code == 422


async def test_concurrent_puts_cannot_pass_the_cap(
    client: AsyncClient, user_headers: Headers, seeded: SeedIds, pg_url: str
) -> None:
    engine = make_engine(pg_url)
    async with make_session_factory(engine)() as s:
        s.add_all(Favorite(user_id="u1", kind="driver", ref=f"x{i}") for i in range(99))
        await s.commit()
    h = user_headers("u1")
    paths = ["driver/steady", "driver/swapper", "driver/dnfer", "team/alpha", "team/beta"]
    results = await asyncio.gather(*(client.put(f"/v1/favorites/{p}", headers=h) for p in paths))
    assert sorted(r.status_code for r in results) == [204, 409, 409, 409, 409]
    async with make_session_factory(engine)() as s:
        n = await s.scalar(text("select count(*) from favorites where user_id = 'u1'"))
    await engine.dispose()
    assert n == 100


async def test_rate_limit_is_per_route_not_per_concrete_url(
    client: AsyncClient,
    user_headers: Headers,
    seeded: SeedIds,
    redis_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    redis = Redis.from_url(redis_url)
    await redis.flushdb()  # other tests in this minute share the route bucket
    # one fixed window, so a minute boundary mid-test cannot reset the bucket
    monkeypatch.setattr(rate_limit_mod, "time", SimpleNamespace(time=lambda: 1_800_000_000.0))
    try:
        h = user_headers("u1")
        codes = [
            (await client.put(f"/v1/favorites/driver/r{i}", headers=h)).status_code
            for i in range(121)
        ]
        assert codes[:120] == [404] * 120
        assert codes[120] == 429
        # Same IP, other user: buckets are per user (web server calls share one address).
        other = await client.put("/v1/favorites/driver/r0", headers=user_headers("u2"))
        assert other.status_code == 404
    finally:
        await redis.flushdb()
        await redis.aclose()
