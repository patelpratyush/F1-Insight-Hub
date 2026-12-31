"""Process a finished session's laps into per-lap Parquet telemetry plus a DB index."""

import asyncio
import io
import resource
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import httpx
import pyarrow as pa
import pyarrow.parquet as pq
import structlog
from f1_core.telemetry.resample import ResampledLap, resample_lap
from f1_core.telemetry.sectors import LapSummary, is_valid_lap
from f1_db.base import utcnow
from f1_db.models import (
    Driver,
    LapRecord,
    PitStop,
    Race,
    RaceSession,
    Season,
    Stint,
    TelemetryIndex,
    TelemetryStatus,
)
from sqlalchemy import delete, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from f1_worker.jobs.entrants import drivers_by_number
from f1_worker.jobs.session_rows import (
    NO_LAPS,
    SOURCE,
    IncompleteAnswerError,
    check_complete,
    forget_wrong_drivers,
    pit_rows,
    put_rows,
    stint_rows,
)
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
TELEMETRY_TYPES = ("R", "Q", "SPRINT", "SQ")

log = structlog.get_logger()


class BlobStore(Protocol):
    async def alist_prefix(self, prefix: str) -> list[str]: ...

    async def aput_bytes(self, key: str, data: bytes, content_type: str) -> None: ...


class Loader(Protocol):
    async def load(
        self, year: int, rnd: int, session_type: str, starts_at: datetime, key: int | None
    ) -> SessionData: ...


# A race has over a thousand laps, one file each. One at a time took ten minutes.
UPLOADS = 8  # boto3 keeps 10 connections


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
        before = (known.status, known.error, known.updated_at) if known else (None, None, utcnow())
    began, spent = time.monotonic(), dict.fromkeys(("cutting", "storing", "database"), 0.0)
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
        check_complete(data.records["laps"], data.records["stints"])
        if not data.laps():
            raise IncompleteAnswerError(NO_LAPS)
        laps: dict[str, list[tuple[uuid.UUID, LapSummary]]] = {}
        for lap in {(x.driver_ref, x.lap_number): x for x in data.laps()}.values():
            did = drivers.get(int(lap.driver_ref)) if lap.driver_ref.isdigit() else None
            if did is not None:
                laps.setdefault(lap.driver_ref, []).append((did, lap))
        folder = f"telemetry/{year}/{rnd}/{rs.type}/"
        there = set(await store.alist_prefix(folder))  # immutable: write only missing files
        index_rows: list[dict[str, Any]] = []
        without: list[str] = []  # good laps that OpenF1 has no car data for
        gate = asyncio.Semaphore(UPLOADS)
        stored = 0

        def cut(names: set[str]) -> list[tuple[dict[str, Any], bytes | None]]:
            start, out = time.monotonic(), []
            for did, lap in (x for name in names for x in laps.get(name, [])):
                if not is_valid_lap(lap):
                    continue
                raw = data.lap_telemetry(lap.driver_ref, lap.lap_number)
                if raw is None:
                    without.append(f"{refs[did]}:{lap.lap_number}")
                    continue
                try:
                    resampled = resample_lap(raw, POINTS)
                except ValueError as exc:  # a car that stood still, say: only this lap is lost
                    log.warning("lap_unusable", lap=f"{refs[did]}:{lap.lap_number}", error=str(exc))
                    continue
                key = f"{folder}{refs[did]}/{lap.lap_number}.{KEY_SUFFIX}"
                row = {
                    "driver_id": did,
                    "lap_number": lap.lap_number,
                    "object_key": key,
                    "points": len(resampled.distance_m),
                    "quality": resampled.quality,
                    "lap_time_ms": lap.lap_time_ms,
                }
                out.append((row, None if key in there else to_parquet(resampled)))
            spent["cutting"] += time.monotonic() - start
            return out

        async def save(key: str, file: bytes) -> None:
            nonlocal stored
            async with gate:
                start = time.monotonic()
                await store.aput_bytes(key, file, "application/vnd.apache.parquet")
                spent["storing"] += (time.monotonic() - start) / UPLOADS
                stored += 1

        async def finish(names: set[str]) -> None:
            files = await asyncio.to_thread(cut, names)
            index_rows.extend(row for row, _ in files)
            await asyncio.gather(*(save(r["object_key"], file) for r, file in files if file))

        # The next drivers download while the files of the last ones are cut and stored.
        parts: list[asyncio.Task[None]] = []
        try:
            async for names in data.drivers():
                parts.append(asyncio.create_task(finish(names)))
            await asyncio.gather(*parts)
        finally:
            for part in parts:
                part.cancel()
            await asyncio.gather(*parts, return_exceptions=True)

        if len(without) > len(index_rows):
            raise IncompleteAnswerError(f"OpenF1 has no car data for {len(without)} of its laps")
        if without:
            log.warning("laps_without_car_data", number=len(without), some=without[:5])

        start = time.monotonic()
        lap_rows = [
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
            for own in laps.values()
            for did, lap in own
        ]
        made: dict[str, Any] = {"source": SOURCE, "ingested_at": utcnow()}
        stops = pit_rows(data.records["pit"], drivers)
        tyres = stint_rows(data.records["stints"], drivers)
        async with session_factory() as s:
            tables = (LapRecord, TelemetryIndex, PitStop, Stint)
            await forget_wrong_drivers(s, race_session_id, rs.race_id, lap_rows, drivers, tables)
            # Laps that turned out not to count since: deleted by the stewards, for one.
            void = [
                (did, lap.lap_number)
                for own in laps.values()
                for did, lap in own
                if lap.deleted or lap.is_pit_in or lap.is_pit_out
            ]
            await s.execute(
                delete(TelemetryIndex).where(
                    TelemetryIndex.race_session_id == race_session_id,
                    tuple_(TelemetryIndex.driver_id, TelemetryIndex.lap_number).in_(void),
                )
            )
            await put_rows(s, LapRecord, race_session_id, lap_rows, **made)
            await put_rows(s, TelemetryIndex, race_session_id, index_rows)
            await put_rows(s, PitStop, race_session_id, stops, **made)
            await put_rows(s, Stint, race_session_id, tyres, "stint_number", **made)
            await s.commit()
        spent["database"] = time.monotonic() - start
    except Exception as exc:
        log.error("telemetry_failed", race_session_id=str(race_session_id), error=str(exc))
        error = str(exc)[:500]
        status = "failed"
        if isinstance(exc, (httpx.TransportError, httpx.HTTPStatusError)):
            status = "waiting"
        elif isinstance(exc, IncompleteAnswerError):
            # OpenF1 completes a session within days. After that the same answer twice, hours
            # apart, means that it hasn't got it. Once could be an accident.
            old = rs.starts_at < utcnow() - COMPLETE_AFTER
            again = before[1] == error and before[2] < utcnow() - ABANDONED_AFTER
            status = "missing" if old and (again or before[0] == "missing") else "waiting"
        if not ready:
            await _set_status(session_factory, race_session_id, status, error)
        if isinstance(exc, IncompleteAnswerError):
            raise IncompleteAnswerError(f"{year}/{rnd}/{rs.type}: {error}") from exc
        raise
    await _set_status(session_factory, race_session_id, "ready")
    log.info(
        "telemetry_session",
        session=f"{year}/{rnd}/{rs.type}",
        laps=len(lap_rows),
        files_stored=stored,
        files_there=len(index_rows) - stored,
        requests=data.traffic.requests,
        seconds=round(time.monotonic() - began, 1),
        downloading=round(data.traffic.seconds, 1),  # these three overlap
        **{k: round(v, 1) for k, v in spent.items()},
        peak_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024,
    )
    return len(index_rows)


# Longer than any run may take (120 minutes in scheduled-jobs.yml).
ABANDONED_AFTER = timedelta(hours=3)
COMPLETE_AFTER = timedelta(days=7)
# What OpenF1 hasn't got it may still add: a dozen looks, five requests each, and then no more.
LOOK_AGAIN_EVERY = timedelta(days=30)
LOOK_AGAIN_UNTIL = timedelta(days=365)


async def sessions_needing_telemetry(
    session_factory: async_sessionmaker[AsyncSession], limit: int = 3
) -> list[uuid.UUID]:
    """Finished sessions (R, Q, SPRINT, SQ, 2023+) never processed, newest first. After them those
    whose processing was cut off, by a killed run for example, or has to wait for OpenF1: longest
    ago first, so that one that ends every run it is in can't keep the others waiting. Those that
    OpenF1 hasn't got are looked for once a month until a year after the session.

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
                        TelemetryStatus.status.in_(("processing", "waiting"))
                        & (TelemetryStatus.updated_at < utcnow() - ABANDONED_AFTER)
                    )
                    | (
                        (TelemetryStatus.status == "missing")
                        & (TelemetryStatus.updated_at < utcnow() - LOOK_AGAIN_EVERY)
                        & (RaceSession.starts_at > utcnow() - LOOK_AGAIN_UNTIL)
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
