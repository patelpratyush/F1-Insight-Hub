"""Process a finished session's laps into per-lap Parquet telemetry plus a DB index."""

import asyncio
import io
import uuid
from datetime import UTC, datetime, timedelta
from itertools import batched
from typing import Any, Protocol

import pyarrow as pa
import pyarrow.parquet as pq
import structlog
from f1_core.ids import uuid7
from f1_core.telemetry.resample import ResampledLap, resample_lap
from f1_core.telemetry.sectors import LapSummary, is_valid_lap
from f1_db.base import utcnow
from f1_db.models import (
    Driver,
    LapRecord,
    Race,
    RaceSession,
    Season,
    TelemetryIndex,
    TelemetryStatus,
)
from sqlalchemy import delete, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from f1_worker.jobs.entrants import drivers_by_number
from f1_worker.sources.openf1_telemetry import (
    FIRST_TELEMETRY_YEAR,
    SessionData,
    UnsupportedSessionError,
)

COLUMNS = ("distance_m", "time_s", "speed_kph", "throttle_pct", "brake", "gear", "rpm", "x", "y")
POINTS = 500
# Objects are immutable, so a change to their contents needs a new suffix. v2 added `z`; v3 credits
# laps by the session's entry list (before, a number that changed hands could name the wrong driver
# in past seasons). The api reads all of them: the index row says which file a lap has.
KEY_SUFFIX = "v3.parquet"
SOURCE = "openf1"
TELEMETRY_TYPES = ("R", "Q", "SPRINT", "SQ")

log = structlog.get_logger()


class BlobStore(Protocol):
    async def aexists(self, key: str) -> bool: ...

    async def aput_bytes(self, key: str, data: bytes, content_type: str) -> None: ...


class Loader(Protocol):
    async def load(
        self, year: int, rnd: int, session_type: str, starts_at: datetime, key: int | None
    ) -> SessionData: ...


# A race has over a thousand laps, one file and two rows each. One at a time took ten minutes.
UPLOADS = 8  # boto3 keeps 10 connections
ROWS_AT_ONCE = 1000  # Postgres takes 32767 values in one statement


def to_parquet(lap: ResampledLap) -> bytes:
    columns = COLUMNS if lap.z is None else (*COLUMNS, "z")
    table = pa.table({c: getattr(lap, c) for c in columns})
    buf = io.BytesIO()
    pq.write_table(table, buf, compression="zstd")
    return buf.getvalue()


async def _set_status(
    session_factory: async_sessionmaker[AsyncSession],
    rsid: uuid.UUID,
    status: str,
    error: str | None = None,
) -> None:
    async with session_factory() as s:
        await s.execute(
            insert(TelemetryStatus)
            .values(race_session_id=rsid, status=status, error=error, updated_at=utcnow())
            .on_conflict_do_update(
                index_elements=["race_session_id"],
                set_={"status": status, "error": error, "updated_at": utcnow()},
            )
        )
        await s.commit()


async def process_session_telemetry(
    session_factory: async_sessionmaker[AsyncSession],
    store: BlobStore,
    loader: Loader,
    race_session_id: uuid.UUID,
) -> int:
    """Returns laps indexed. Index rows are committed only after every file is written, so a
    failure leaves nothing indexed (files already written are immutable and reused next run)."""
    async with session_factory() as s:
        row = (
            await s.execute(
                select(RaceSession, Race.round, Season.year)
                .join(Race, Race.id == RaceSession.race_id)
                .join(Season, Season.id == Race.season_id)
                .where(RaceSession.id == race_session_id)
            )
        ).one()
        rs, rnd, year = row
        # Reprocessing a session people can already read: it stays readable, whatever happens.
        known = await s.get(TelemetryStatus, race_session_id)
        ready = known is not None and known.status == "ready"
    if not ready:
        await _set_status(session_factory, race_session_id, "processing")
    try:
        data = await loader.load(year, rnd, rs.type, rs.starts_at, rs.openf1_session_key)
        async with session_factory() as s:
            drivers = await drivers_by_number(s, rs.race_id, data.entries())
            known_refs = select(Driver.id, Driver.ref).where(Driver.id.in_(drivers.values()))
            refs = {did: ref for did, ref in (await s.execute(known_refs)).all()}
        if not drivers:
            raise UnsupportedSessionError("No entry list, so its laps can't be credited")
        laps: list[LapSummary] = await asyncio.to_thread(data.laps)
        index_rows: list[dict[str, Any]] = []
        lap_rows: list[dict[str, Any]] = []
        gate = asyncio.Semaphore(UPLOADS)

        async def save(key: str, lap: ResampledLap) -> None:
            async with gate:
                if not await store.aexists(key):  # immutable: write only missing keys
                    await store.aput_bytes(key, to_parquet(lap), "application/vnd.apache.parquet")

        files: list[tuple[str, ResampledLap]] = []
        for lap in laps:
            did = drivers.get(int(lap.driver_ref)) if lap.driver_ref.isdigit() else None
            if did is None:
                continue
            lap_rows.append(
                {
                    "driver_id": did,
                    "lap_number": lap.lap_number,
                    "lap_time_ms": lap.lap_time_ms,
                    "s1_ms": lap.s1_ms,
                    "s2_ms": lap.s2_ms,
                    "s3_ms": lap.s3_ms,
                    "is_pit_out": lap.is_pit_out,
                    "compound": lap.compound,
                }
            )
            if not is_valid_lap(lap):
                continue
            raw = await asyncio.to_thread(data.lap_telemetry, lap.driver_ref, lap.lap_number)
            if raw is None:
                continue
            resampled = resample_lap(raw, POINTS)
            key = f"telemetry/{year}/{rnd}/{rs.type}/{refs[did]}/{lap.lap_number}.{KEY_SUFFIX}"
            files.append((key, resampled))
            index_rows.append(
                {
                    "driver_id": did,
                    "lap_number": lap.lap_number,
                    "object_key": key,
                    "points": len(resampled.distance_m),
                    "quality": resampled.quality,
                    "lap_time_ms": lap.lap_time_ms,
                }
            )
        await asyncio.gather(*(save(key, resampled) for key, resampled in files))
        async with session_factory() as s:
            for model, rows in ((LapRecord, lap_rows), (TelemetryIndex, index_rows)):
                # What this session no longer has: laps withdrawn, or once credited wrongly.
                if kept := {(r["driver_id"], r["lap_number"]) for r in rows}:
                    gone = tuple_(model.driver_id, model.lap_number).not_in(kept)
                    await s.execute(
                        delete(model).where(model.race_session_id == race_session_id, gone)
                    )
            made = {"source": SOURCE, "ingested_at": utcnow()}
            for model, rows, extra in (
                (LapRecord, lap_rows, made),
                (TelemetryIndex, index_rows, {}),
            ):
                # A lap listed twice can't be in one statement twice: the last one counts.
                once = {(r["driver_id"], r["lap_number"]): r for r in rows}.values()
                for batch in batched(once, ROWS_AT_ONCE, strict=False):
                    new = insert(model).values(
                        [
                            {"id": uuid7(), "race_session_id": race_session_id, **extra, **r}
                            for r in batch
                        ]
                    )
                    await s.execute(
                        new.on_conflict_do_update(
                            index_elements=["race_session_id", "driver_id", "lap_number"],
                            set_={
                                k: new.excluded[k]
                                for k in batch[0]
                                if k not in ("driver_id", "lap_number")
                            },
                        )
                    )
            await s.commit()
    except Exception as exc:
        log.error("telemetry_failed", race_session_id=str(race_session_id), error=str(exc))
        if not ready:
            await _set_status(session_factory, race_session_id, "failed", str(exc)[:500])
        raise
    await _set_status(session_factory, race_session_id, "ready")
    return len(index_rows)


# Longer than any run may take (120 minutes in scheduled-jobs.yml).
ABANDONED_AFTER = timedelta(hours=3)


async def sessions_needing_telemetry(
    session_factory: async_sessionmaker[AsyncSession], limit: int = 3
) -> list[uuid.UUID]:
    """Finished sessions (R, Q, SPRINT, SQ, 2023+) never processed, newest first. After them those
    whose processing was cut off, by a killed run for example: longest ago first, so that one that
    ends every run it is in can't keep the others waiting.

    Failed sessions are skipped: a permanent failure would otherwise hold a nightly slot forever.
    Retry them with `python -m f1_worker.run_once --reprocess failed`.
    """
    async with session_factory() as s:
        ids = (
            await s.execute(
                select(RaceSession.id)
                .outerjoin(TelemetryStatus, TelemetryStatus.race_session_id == RaceSession.id)
                .where(
                    RaceSession.status == "finished",
                    RaceSession.type.in_(TELEMETRY_TYPES),
                    TelemetryStatus.status.is_(None)
                    | (
                        (TelemetryStatus.status == "processing")
                        & (TelemetryStatus.updated_at < utcnow() - ABANDONED_AFTER)
                    ),
                    RaceSession.starts_at >= datetime(FIRST_TELEMETRY_YEAR, 1, 1, tzinfo=UTC),
                )
                .order_by(
                    TelemetryStatus.updated_at.asc().nulls_first(), RaceSession.starts_at.desc()
                )
                .limit(limit)
            )
        ).scalars()
        return list(ids)
