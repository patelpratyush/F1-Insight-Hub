"""After a session: persist laps, pit stops and stints from OpenF1, then let Redis expire."""

import uuid
from typing import Any, Protocol

from f1_core.ids import uuid7
from f1_db.base import utcnow
from f1_db.models import LapRecord, PitStop, RaceSession, Stint
from sqlalchemy import delete, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from f1_worker.jobs.entrants import drivers_by_number
from f1_worker.runs import record_run

SOURCE = "openf1"
REDIS_TTL_SECONDS = 6 * 3600


class RecordSource(Protocol):
    async def records(self, endpoint: str, session_key: int) -> list[dict[str, Any]]: ...


def _ms(seconds: Any) -> int | None:
    return None if seconds is None else round(float(seconds) * 1000)


async def _drop_others(
    s: AsyncSession, model: Any, number: Any, rsid: uuid.UUID, kept: set[tuple[uuid.UUID, int]]
) -> None:
    """Rows this session no longer has: withdrawn laps, or laps once credited to the wrong driver.
    Does nothing when the source had nothing, so an outage never empties a session."""
    if kept:
        await s.execute(
            delete(model).where(
                model.race_session_id == rsid, tuple_(model.driver_id, number).not_in(kept)
            )
        )


async def flush_live_session(ctx: dict[str, Any], race_session_id: uuid.UUID) -> int:
    session_factory = ctx["session_factory"]
    source: RecordSource = ctx["openf1"]
    async with record_run(session_factory, "live_flush") as run:
        async with session_factory() as s:
            rs = await s.get(RaceSession, race_session_id)
            if rs is None or rs.openf1_session_key is None:
                return 0
            key = rs.openf1_session_key
            entries = await source.records("drivers", key)
            drivers = await drivers_by_number(s, rs.race_id, entries)
            written = 0
            kept: set[tuple[uuid.UUID, int]] = set()
            for r in await source.records("laps", key):
                did = drivers.get(r.get("driver_number") or -1)
                if did is None or r.get("lap_number") is None:
                    continue
                values: dict[str, Any] = {
                    "lap_time_ms": _ms(r.get("lap_duration")),
                    "s1_ms": _ms(r.get("duration_sector_1")),
                    "s2_ms": _ms(r.get("duration_sector_2")),
                    "s3_ms": _ms(r.get("duration_sector_3")),
                    "is_pit_out": bool(r.get("is_pit_out_lap")),
                }
                await s.execute(
                    insert(LapRecord)
                    .values(
                        id=uuid7(),
                        race_session_id=rs.id,
                        driver_id=did,
                        lap_number=r["lap_number"],
                        source=SOURCE,
                        ingested_at=utcnow(),
                        **values,
                    )
                    .on_conflict_do_update(
                        index_elements=["race_session_id", "driver_id", "lap_number"], set_=values
                    )
                )
                kept.add((did, r["lap_number"]))
                written += 1
            await _drop_others(s, LapRecord, LapRecord.lap_number, rs.id, kept)
            kept = set()
            for r in await source.records("pit", key):
                did = drivers.get(r.get("driver_number") or -1)
                if did is None or r.get("lap_number") is None:
                    continue
                values = {"duration_ms": _ms(r.get("pit_duration"))}
                await s.execute(
                    insert(PitStop)
                    .values(
                        id=uuid7(),
                        race_session_id=rs.id,
                        driver_id=did,
                        lap_number=r["lap_number"],
                        source=SOURCE,
                        ingested_at=utcnow(),
                        **values,
                    )
                    .on_conflict_do_update(
                        index_elements=["race_session_id", "driver_id", "lap_number"], set_=values
                    )
                )
                kept.add((did, r["lap_number"]))
                written += 1
            await _drop_others(s, PitStop, PitStop.lap_number, rs.id, kept)
            kept = set()
            for r in await source.records("stints", key):
                did = drivers.get(r.get("driver_number") or -1)
                if did is None or None in (r.get("stint_number"), r.get("lap_start")):
                    continue
                values = {
                    "compound": r.get("compound") or "UNKNOWN",
                    "lap_start": r["lap_start"],
                    "lap_end": r.get("lap_end"),
                }
                await s.execute(
                    insert(Stint)
                    .values(
                        id=uuid7(),
                        race_session_id=rs.id,
                        driver_id=did,
                        stint_number=r["stint_number"],
                        source=SOURCE,
                        ingested_at=utcnow(),
                        **values,
                    )
                    .on_conflict_do_update(
                        index_elements=["race_session_id", "driver_id", "stint_number"],
                        set_=values,
                    )
                )
                kept.add((did, r["stint_number"]))
                written += 1
            await _drop_others(s, Stint, Stint.stint_number, rs.id, kept)
            await s.commit()
        base = f"live:{key}"
        for suffix in ("", ":state", ":seq", ":seen", ":cursor"):
            await ctx["redis"].expire(f"{base}{suffix}", REDIS_TTL_SECONDS)
        run.rows = written
        return written
