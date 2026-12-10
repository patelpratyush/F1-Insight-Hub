"""Strategy simulation load check (plain asyncio).

    uv run python apps/api/tests/load/strategy_simulate.py

Env: DATABASE_URL (migrated), REDIS_URL. Starts the api with uvicorn in its own process (as in
production), then sends 50 concurrent POST /v1/strategy/simulate requests (5000 simulations x
3 strategies, distinct seeds so none is served from the cache) while polling /healthz every
50 ms:

1. simulate p95 < 4 s
2. /healthz p95 < 50 ms during the burst (the event loop stays responsive)

Exits 1 when a budget is missed. TRUSTED_PROXY_HOPS=1 and a distinct X-Forwarded-For per request
keep the 20/min per-IP rate limit out of the measurement.
"""

import asyncio
import socket
import statistics
import subprocess
import sys
import time
import uuid

import httpx

N = 50
SIM_P95_S, HEALTH_P95_MS = 4.0, 50.0
RUN = uuid.uuid4().int % 1_000_000  # fresh seeds every run: never a cache hit

CHILD = """
import sys, uvicorn
from f1_api.config import Settings
from f1_api.main import create_app
uvicorn.run(create_app(Settings(trusted_proxy_hops=1)), port=int(sys.argv[1]), log_level="warning")
"""


def body(seed: int) -> dict[str, object]:
    def strategy(name: str, *stints: tuple[str, int]) -> dict[str, object]:
        return {"name": name, "stints": [{"compound": c, "laps": n} for c, n in stints]}

    return {
        "total_laps": 57,
        "pit_loss_s": 21.0,
        "safety_car_probability": 0.3,
        "wet": False,
        "strategies": [
            strategy("One stop", ("MEDIUM", 27), ("HARD", 30)),
            strategy("Two stop", ("SOFT", 19), ("MEDIUM", 19), ("MEDIUM", 19)),
            strategy("Soft-Hard", ("SOFT", 20), ("HARD", 37)),
        ],
        "n": 5000,
        "seed": seed,
    }


def p95(values: list[float]) -> float:
    return statistics.quantiles(values, n=20)[-1]


def start_api() -> tuple[subprocess.Popen[bytes], int]:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = int(sock.getsockname()[1])
    return subprocess.Popen([sys.executable, "-c", CHILD, str(port)]), port  # noqa: S603


def stop_api(proc: subprocess.Popen[bytes]) -> None:
    proc.terminate()
    proc.wait(timeout=30)


async def main() -> int:
    proc, port = start_api()
    try:
        async with httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{port}",
            timeout=60,
            limits=httpx.Limits(max_connections=N + 5),
        ) as http:
            for _ in range(100):
                try:
                    (await http.get("/healthz")).raise_for_status()
                    break
                except httpx.HTTPError:
                    await asyncio.sleep(0.2)

            async def simulate(i: int) -> float:
                t0 = time.perf_counter()
                r = await http.post(
                    "/v1/strategy/simulate",
                    json=body(RUN * 100 + i),
                    headers={"X-Forwarded-For": f"10.1.{i}.1"},
                )
                r.raise_for_status()
                assert r.json()["cached"] is False
                return time.perf_counter() - t0

            health: list[float] = []
            done = asyncio.Event()

            async def poll() -> None:
                while not done.is_set():
                    t0 = time.perf_counter()
                    (await http.get("/healthz")).raise_for_status()
                    health.append((time.perf_counter() - t0) * 1000)
                    await asyncio.sleep(0.05)

            poller = asyncio.create_task(poll())
            sims = await asyncio.gather(*(simulate(i) for i in range(N)))
            done.set()
            await poller
    finally:
        stop_api(proc)

    sim_p95, health_p95 = p95(sims), p95(health)
    print(
        f"simulate: n={N} p50={statistics.median(sims):.2f}s p95={sim_p95:.2f}s"
        f" max={max(sims):.2f}s"
    )
    print(f"healthz during load: n={len(health)} p95={health_p95:.1f}ms max={max(health):.1f}ms")
    ok = sim_p95 < SIM_P95_S and health_p95 < HEALTH_P95_MS
    print("OK" if ok else "BUDGET MISSED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
