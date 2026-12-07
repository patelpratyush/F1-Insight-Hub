from datetime import UTC, date, datetime

import pytest
from f1_db.models import (
    Driver,
    Race,
    RaceSession,
    Season,
    TelemetryIndex,
    TelemetryStatus,
)
from f1_db.session import make_session_factory
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine


async def test_tables_exist(engine: AsyncEngine) -> None:
    async with engine.connect() as conn:
        names = await conn.run_sync(lambda c: set(inspect(c).get_table_names()))
    assert names >= {"telemetry_index", "telemetry_status"}


async def test_index_unique_per_session_driver_lap_and_status_row(engine: AsyncEngine) -> None:
    factory = make_session_factory(engine)
    async with factory() as s:
        season = Season(year=2097)
        driver = Driver(ref="tel_d", given_name="T", family_name="D")
        s.add_all([season, driver])
        await s.flush()
        race = Race(
            season_id=season.id, round=1, name="GP", circuit_name="C", race_date=date(2097, 3, 1)
        )
        s.add(race)
        await s.flush()
        rs = RaceSession(race_id=race.id, type="R", starts_at=datetime(2097, 3, 1, tzinfo=UTC))
        s.add(rs)
        await s.flush()
        s.add(TelemetryStatus(race_session_id=rs.id, status="pending"))
        row = dict(
            race_session_id=rs.id,
            driver_id=driver.id,
            lap_number=3,
            object_key="telemetry/2097/1/R/tel_d/3.parquet",
            points=500,
            quality="ok",
            lap_time_ms=90000,
        )
        s.add(TelemetryIndex(**row))
        await s.commit()
        status = await s.get(TelemetryStatus, rs.id)
        assert status is not None and status.status == "pending" and status.error is None
        s.add(TelemetryIndex(**row))
        with pytest.raises(IntegrityError):
            await s.commit()
