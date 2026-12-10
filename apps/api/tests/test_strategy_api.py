import asyncio
import time
from collections.abc import AsyncIterator
from typing import Any

import f1_core.strategy as core_strategy
import pytest
from f1_api.services import strategy as strategy_service
from httpx import AsyncClient
from redis.asyncio import Redis

URL = "/v1/strategy/simulate"


def st(name: str, *stints: tuple[str, int]) -> dict[str, Any]:
    return {"name": name, "stints": [{"compound": c, "laps": n} for c, n in stints]}


def body(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "season": None,
        "round": None,
        "total_laps": 57,
        "pit_loss_s": 21.0,
        "safety_car_probability": 0.3,
        "wet": False,
        "strategies": [
            st("One stop", ("MEDIUM", 27), ("HARD", 30)),
            st("Two stop", ("SOFT", 19), ("MEDIUM", 19), ("MEDIUM", 19)),
            st("Soft-Hard", ("SOFT", 20), ("HARD", 37)),
        ],
        "n": 5000,
        "seed": 1,
    }
    return {**base, **over}


@pytest.fixture(autouse=True)
async def clean(redis_url: str, pg_url: str) -> AsyncIterator[None]:
    """Fresh rate-limit buckets and simulation cache per test."""
    from f1_db.session import make_engine
    from sqlalchemy import text

    r = Redis.from_url(redis_url, decode_responses=True)
    await r.flushdb()
    await r.aclose()
    engine = make_engine(pg_url)
    async with engine.begin() as conn:
        await conn.execute(text("truncate strategy_simulations"))
    await engine.dispose()
    yield


async def test_simulate_returns_sorted_comparisons_with_fallback_explanation(
    client: AsyncClient,
) -> None:
    start = time.perf_counter()
    r = await client.post(URL, json=body())
    elapsed = time.perf_counter() - start
    assert r.status_code == 200, r.text
    data = r.json()
    assert elapsed < 1.5
    comps = data["comparisons"]
    assert [c["mean_time_s"] for c in comps] == sorted(c["mean_time_s"] for c in comps)
    assert comps[0]["delta_to_best_s"] == 0.0
    assert {c["name"] for c in comps} == {"One stop", "Two stop", "Soft-Hard"}
    assert abs(sum(c["win_prob_vs_best"] for c in comps) - 1.0) < 1e-9
    assert data["explanation_source"] == "fallback"  # no ANTHROPIC_API_KEY in tests
    assert data["explanation"]["headline"]
    assert data["cached"] is False and len(data["params_hash"]) == 64


async def test_identical_request_returns_same_id_cached_and_get_by_id(client: AsyncClient) -> None:
    first = (await client.post(URL, json=body())).json()
    second = (await client.post(URL, json=body())).json()
    assert second["id"] == first["id"] and second["cached"] is True
    assert second["comparisons"] == first["comparisons"]
    other = (await client.post(URL, json=body(seed=2))).json()
    assert other["id"] != first["id"]
    stored = await client.get(f"/v1/strategy/simulations/{first['id']}")
    assert stored.status_code == 200 and stored.json()["comparisons"] == first["comparisons"]
    missing = await client.get("/v1/strategy/simulations/00000000-0000-0000-0000-000000000000")
    assert missing.status_code == 404


async def test_invalid_stint_returns_422_with_code(client: AsyncClient) -> None:
    bad = body(strategies=[{"name": "x", "stints": [{"compound": "SOFT", "laps": 57}]}])
    r = await client.post(URL, json=bad)
    assert r.status_code == 422
    problem = r.json()
    assert problem["code"] == "NEEDS_TWO_COMPOUNDS" and problem["message"]
    assert problem["strategy"] == 0
    assert r.headers["content-type"] == "application/problem+json"
    zero = body(strategies=[st("x", ("SOFT", 0), ("HARD", 57))])
    assert (await client.post(URL, json=zero)).json()["code"] == "EMPTY_STINT"


async def test_simulation_cap_and_field_limits_return_422(client: AsyncClient) -> None:
    four = [*body()["strategies"], st("Hard-Medium", ("HARD", 30), ("MEDIUM", 27))]
    assert (await client.post(URL, json=body(n=15_000, strategies=four))).status_code == 200
    r = await client.post(URL, json=body(n=20_000, strategies=four))  # 80,000 > 60,000
    assert r.status_code == 422 and r.json()["code"] == "TOO_MANY_SIMULATIONS"
    assert (await client.post(URL, json=body(total_laps=90))).status_code == 422
    assert (await client.post(URL, json=body(strategies=[]))).status_code == 422
    long_name = body(strategies=[{"name": "x" * 41, "stints": [{"compound": "SOFT", "laps": 57}]}])
    assert (await client.post(URL, json=long_name)).status_code == 422


async def test_concurrent_identical_requests_compute_once(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = 0
    real = core_strategy.compare_strategies

    def counting(*args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        time.sleep(0.3)  # widen the race window
        return real(*args, **kwargs)

    monkeypatch.setattr(strategy_service, "compare_strategies", counting)
    results = await asyncio.gather(*(client.post(URL, json=body(seed=7)) for _ in range(4)))
    assert all(r.status_code == 200 for r in results)
    assert len({r.json()["id"] for r in results}) == 1
    assert calls == 1


async def test_rate_limited_to_20_per_minute(client: AsyncClient) -> None:
    small = body(n=500, strategies=body()["strategies"][:1])
    codes = [(await client.post(URL, json={**small, "seed": i})).status_code for i in range(21)]
    assert codes[:20] == [200] * 20 and codes[20] == 429
