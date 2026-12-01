"""Seed processed telemetry for the 2025 round 1 race (synthetic laps; no network): Parquet laps
in object storage plus the index/status/lap rows. Run after seed_browse.py (needs its drivers and
calendar). Used by the CI e2e job for the telemetry compare page.

Env: DATABASE_URL, S3_ENDPOINT, S3_ACCESS_KEY, S3_SECRET_KEY, S3_BUCKET.
"""

import asyncio
import os

import numpy as np
from f1_core.telemetry.resample import RawLap, resample_lap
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
from f1_worker.jobs.telemetry import to_parquet
from sqlalchemy import delete, select

YEAR, ROUND, TYPE = 2025, 1, "R"
PARQUET = "application/vnd.apache.parquet"
# (driver ref, lap, lap time s, sectors ms, has telemetry, pit out). NOR L12 is the faster lap.
LAPS = [
    ("norris", 12, 90.0, (29800, 30100, 30100), True, False),
    ("norris", 13, 99.0, (35000, 32000, 32000), False, True),
    ("max_verstappen", 12, 90.2, (29900, 30000, 30300), True, False),
    ("max_verstappen", 13, 90.6, (30000, 30200, 30400), True, False),
]


def lap_parquet(seconds: float) -> bytes:
    n = 600
    t = np.linspace(0, seconds, n)
    speed = 220 + 80 * np.sin(t / 6)  # corners and straights, so the traces aren't flat
    lap = resample_lap(
        RawLap(
            t_s=t,
            speed_kph=speed,
            throttle_pct=np.clip(50 + 60 * np.sin(t / 6), 0, 100),
            brake=np.sin(t / 6) < -0.6,
            gear=np.clip(np.round(speed / 45), 1, 8).astype(np.int64),
            rpm=8000 + 30 * speed,
            x=np.cos(t / seconds * 2 * np.pi) * 1000,
            y=np.sin(t / seconds * 2 * np.pi) * 600,
            lap_time_ms=int(seconds * 1000),
        )
    )
    return to_parquet(lap)


async def main() -> int:
    store = ObjectStore(
        os.environ.get("S3_ENDPOINT") or None,
        os.environ["S3_ACCESS_KEY"],
        os.environ["S3_SECRET_KEY"],
        os.environ["S3_BUCKET"],
    )
    for attempt in range(30):  # a fresh SeaweedFS creates its bucket shortly after it is healthy
        try:
            store.list_prefix("telemetry/")
            break
        except Exception:
            if attempt == 29:
                raise
            await asyncio.sleep(1)
    engine = make_engine(os.environ["DATABASE_URL"])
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
                for d in (
                    await s.execute(select(Driver).where(Driver.ref.in_({x[0] for x in LAPS})))
                ).scalars()
            }
            for model in (TelemetryIndex, LapRecord, TelemetryStatus):
                await s.execute(delete(model).where(model.race_session_id == rs.id))
            s.add(TelemetryStatus(race_session_id=rs.id, status="ready"))
            for ref, n, seconds, (s1, s2, s3), indexed, pit_out in LAPS:
                d = drivers[ref]
                s.add(
                    LapRecord(
                        race_session_id=rs.id,
                        driver_id=d.id,
                        lap_number=n,
                        lap_time_ms=int(seconds * 1000),
                        s1_ms=s1,
                        s2_ms=s2,
                        s3_ms=s3,
                        is_pit_out=pit_out,
                        compound="SOFT",
                        source="seed",
                    )
                )
                if indexed:
                    key = f"telemetry/{YEAR}/{ROUND}/{TYPE}/{ref}/{n}.parquet"
                    await store.aput_bytes(key, lap_parquet(seconds), PARQUET)
                    s.add(
                        TelemetryIndex(
                            race_session_id=rs.id,
                            driver_id=d.id,
                            lap_number=n,
                            object_key=key,
                            points=500,
                            quality="good",
                            lap_time_ms=int(seconds * 1000),
                        )
                    )
            await s.commit()
    finally:
        await engine.dispose()
    print(f"seeded {len(LAPS)} telemetry laps for {YEAR} round {ROUND} {TYPE}")
    return len(LAPS)


if __name__ == "__main__":
    asyncio.run(main())
