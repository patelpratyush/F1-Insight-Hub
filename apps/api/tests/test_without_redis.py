"""The free deployment has no Redis: everything but live timing has to work."""

import subprocess
import sys
from collections.abc import AsyncIterator

import pytest
from asgi_lifespan import LifespanManager
from auth_fixtures import trusting_verifier
from f1_api.config import Settings
from f1_api.local_redis import LocalRedis
from f1_api.main import create_app
from httpx import ASGITransport, AsyncClient
from seed import YEAR, seed_season


@pytest.fixture
async def lone(settings: Settings) -> AsyncIterator[AsyncClient]:
    app = create_app(
        settings.model_copy(update={"redis_url": "", "s3_bucket": "", "response_cache_ttl": 30})
    )
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
    ):
        app.state.verifier = trusting_verifier()
        yield c


async def test_public_reads_strategy_and_readiness_work(lone: AsyncClient, pg_url: str) -> None:
    await seed_season(pg_url)
    ready = await lone.get("/readyz")
    assert ready.status_code == 200
    assert ready.json() == {"postgres": "ok", "redis": "off", "telemetry_files": "off"}
    assert (await lone.get(f"/v1/calendar?season={YEAR}")).json()
    plan = {
        "name": "a",
        "stints": [{"compound": "MEDIUM", "laps": 30}, {"compound": "HARD", "laps": 27}],
    }
    body = {"total_laps": 57, "pit_loss_s": 22, "safety_car_probability": 0.3, "strategies": [plan]}
    assert (await lone.post("/v1/strategy/simulate", json=body)).status_code == 200


async def test_limits_still_apply(lone: AsyncClient) -> None:
    codes = [(await lone.get("/v1/live/1/snapshot")).status_code for _ in range(2)]
    assert codes == [503, 503]  # says so instead of pretending a session is waiting
    codes = [
        (await lone.get(f"/v1/predictions/runs/{'0' * 32}/simulation")).status_code
        for _ in range(31)
    ]
    assert codes[0] == 404 and codes[-1] == 429


async def test_local_redis_expires_counts_and_stays_small() -> None:
    now = 0.0
    r = LocalRedis(clock=lambda: now, max_keys=3)
    assert [await r.incr("n") for _ in range(2)] == [1, 2]
    await r.expire("n", 10)
    assert await r.incr("n") == 3  # counting on keeps the deadline
    now = 11.0
    assert await r.get("n") is None and await r.incr("n") == 1
    assert await r.set("lock", "1", nx=True, ex=5) is True
    assert await r.set("lock", "1", nx=True, ex=5) is None
    now = 17.0
    assert await r.set("lock", "1", nx=True, ex=5) is True
    for i in range(5):
        await r.set(f"k{i}", "v")
    assert await r.get("k0") is None and await r.get("k4") == "v"
    assert await r.delete("k4") == 1 and await r.delete("k4") == 0
    assert await r.expire("gone", 1) is False


def test_heavy_packages_are_not_loaded_at_start() -> None:
    code = (
        "import sys; from f1_api.main import create_app; create_app();"
        "print([m for m in ('anthropic','boto3','pyarrow','arq') if m in sys.modules])"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)  # noqa: S603
    assert out.stdout.strip() == "[]"
