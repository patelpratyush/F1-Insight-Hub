"""Telemetry compare latency and Parquet-read check (plain asyncio).

    uv run python apps/api/tests/load/telemetry_compare.py

Env: DATABASE_URL, REDIS_URL, S3_ENDPOINT, S3_ACCESS_KEY, S3_SECRET_KEY, S3_BUCKET; run after
seed_browse.py (needs the 2025 calendar and drivers). Seeds 40 synthetic laps into the 2025
round 1 qualifying session (the race keeps the e2e data), then starts the api with uvicorn in its
own process (as in production; sharing a process with 200 clients measures GIL hand-offs, not
the api). The child prints one `READ <key>` line per object-store read so reads can be counted:

1. 200 requests for 200 distinct lap pairs (cold cache), 50 in flight: p95 < 300 ms.
2. 200 requests for one pair (rendered body cached), 50 in flight: p95 < 150 ms.
3. Each lap's Parquet object is read exactly once.

Budget note (user decision, 2026-12-01): the plan asked for 200 *simultaneous* requests at
p95 < 300 / 50 ms, but one uvicorn process can't do that on a laptop even for /healthz
(p95 ~460 ms at 200 in flight). 50 in flight is a realistic burst for one free instance.

Exits 1 when a budget is missed. Uses TRUSTED_PROXY_HOPS=1 and a distinct X-Forwarded-For per
request so the 120/min per-IP rate limit doesn't turn the burst into 429s.
"""

import asyncio
import itertools
import os
import resource
import socket
import statistics
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import httpx
from f1_db.models import (
    Driver,
    LapRecord,
    Race,
    RaceSession,
    Season,
    TelemetryIndex,
    TelemetryStatus,
)
from f1_db.session import make_engine, make_session_factory
from f1_db.storage import ObjectStore
from sqlalchemy import delete, select

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "apps/worker/scripts"))
from seed_telemetry import PARQUET, lap_parquet

YEAR, ROUND, TYPE = 2025, 1, "Q"
DRIVERS = ("norris", "max_verstappen")
LAPS = range(1, 21)  # 2 drivers x 20 laps = 40 laps, 780 possible pairs
N = 200
IN_FLIGHT = 50
COLD_P95_MS, HOT_P95_MS = 300.0, 150.0


def _store() -> ObjectStore:
    return ObjectStore(
        os.environ.get("S3_ENDPOINT") or None,
        os.environ["S3_ACCESS_KEY"],
        os.environ["S3_SECRET_KEY"],
        os.environ["S3_BUCKET"],
    )


async def seed() -> list[str]:
    store = _store()
    engine = make_engine(os.environ["DATABASE_URL"])
    refs: list[str] = []
    try:
        async with make_session_factory(engine)() as s:
            rs = (
                await s.execute(
                    select(RaceSession)
                    .join(Race, Race.id == RaceSession.race_id)
                    .join(Season, Season.id == Race.season_id)
                    .where(Season.year == YEAR, Race.round == ROUND, RaceSession.type == TYPE)
                )
            ).scalar_one()
            rs.status = "finished"
            drivers = {
                d.ref: d
                for d in (await s.execute(select(Driver).where(Driver.ref.in_(DRIVERS)))).scalars()
            }
            for model in (TelemetryIndex, LapRecord, TelemetryStatus):
                await s.execute(delete(model).where(model.race_session_id == rs.id))
            s.add(TelemetryStatus(race_session_id=rs.id, status="ready"))
            for ref, n in itertools.product(DRIVERS, LAPS):
                seconds = 90.0 + n * 0.05 + (0.2 if ref == "max_verstappen" else 0.0)
                key = f"telemetry/{YEAR}/{ROUND}/{TYPE}/{ref}/{n}.parquet"
                await store.aput_bytes(key, lap_parquet(seconds), PARQUET)
                ms = int(seconds * 1000)
                d = drivers[ref]
                s.add(
                    LapRecord(
                        race_session_id=rs.id,
                        driver_id=d.id,
                        lap_number=n,
                        lap_time_ms=ms,
                        is_pit_out=False,
                        compound="SOFT",
                        source="load",
                    )
                )
                s.add(
                    TelemetryIndex(
                        race_session_id=rs.id,
                        driver_id=d.id,
                        lap_number=n,
                        object_key=key,
                        points=500,
                        quality="good",
                        lap_time_ms=ms,
                    )
                )
                refs.append(f"{ref}:{n}")
            await s.commit()
    finally:
        await engine.dispose()
    return refs


# Runs in the child: count object-store reads on stderr, then serve the real app.
CHILD = """
import sys, uvicorn
from f1_api.config import Settings
from f1_api.main import create_app
from f1_db.storage import ObjectStore

original = ObjectStore.aget_bytes

async def counting(self, key):
    print("READ", key, file=sys.stderr, flush=True)
    return await original(self, key)

ObjectStore.aget_bytes = counting
uvicorn.run(create_app(Settings(trusted_proxy_hops=1)), port=int(sys.argv[1]), log_level="warning")
"""


def start_api() -> tuple[subprocess.Popen[str], int]:
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)  # macOS default soft limit is 256
    if soft < 4 * N:  # the child inherits this
        resource.setrlimit(resource.RLIMIT_NOFILE, (min(4 * N, hard), hard))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = int(sock.getsockname()[1])
    proc = subprocess.Popen(  # noqa: S603 - fixed code string and our own interpreter
        [sys.executable, "-c", CHILD, str(port)], stderr=subprocess.PIPE, text=True
    )
    return proc, port


async def burst(http: httpx.AsyncClient, pairs: list[tuple[str, str]]) -> list[float]:
    gate = asyncio.Semaphore(IN_FLIGHT)

    async def one(i: int, a: str, b: str) -> float:
        async with gate:
            return await timed(i, a, b)

    async def timed(i: int, a: str, b: str) -> float:
        t0 = time.perf_counter()
        r = await http.get(
            f"/v1/telemetry/{YEAR}/{ROUND}/{TYPE}/compare",
            params={"a": a, "b": b},
            headers={"X-Forwarded-For": f"10.{i // 250}.{i % 250}.1"},
        )
        r.raise_for_status()
        return (time.perf_counter() - t0) * 1000

    return list(await asyncio.gather(*(one(i, a, b) for i, (a, b) in enumerate(pairs))))


def p95(values: list[float]) -> float:
    return statistics.quantiles(values, n=20)[-1]


async def main() -> int:
    refs = await seed()
    proc, port = start_api()
    limits = httpx.Limits(max_connections=N)
    try:
        async with httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{port}", limits=limits, timeout=30
        ) as http:
            for _ in range(100):
                try:
                    (await http.get("/healthz")).raise_for_status()
                    break
                except httpx.HTTPError:
                    await asyncio.sleep(0.2)
            distinct = list(itertools.combinations(refs, 2))[:N]
            cold = await burst(http, distinct)
            hot = await burst(http, [distinct[0]] * N)
    finally:
        proc.terminate()
        _, err = proc.communicate(timeout=30)
    reads = Counter(line.split(" ", 1)[1] for line in err.splitlines() if line.startswith("READ "))

    touched = {r for pair in distinct for r in pair}
    reread = {k: n for k, n in reads.items() if n != 1}
    cold_p95, hot_p95 = p95(cold), p95(hot)
    for name, ms, p, budget in (
        ("distinct pairs", cold, cold_p95, COLD_P95_MS),
        ("same pair", hot, hot_p95, HOT_P95_MS),
    ):
        print(f"{name}: p50={statistics.median(ms):.1f}ms p95={p:.1f}ms (budget {budget:.0f})")
    print(f"parquet reads: {sum(reads.values())} for {len(touched)} laps; re-read: {reread or 0}")
    ok = cold_p95 < COLD_P95_MS and hot_p95 < HOT_P95_MS and not reread
    ok = ok and len(reads) == len(touched)
    print("OK" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
