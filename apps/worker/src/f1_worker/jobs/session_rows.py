"""What OpenF1 lists for one session (laps, stops, tyres) as rows, written in few statements."""

import uuid
from collections.abc import Mapping, Sequence
from itertools import batched
from typing import Any

from f1_core.ids import uuid7
from sqlalchemy import delete, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

SOURCE = "openf1"
ROWS_AT_ONCE = 1000  # Postgres takes 32767 values in one statement
Drivers = Mapping[int, uuid.UUID]
Rows = list[dict[str, Any]]


def ms(seconds: Any) -> int | None:
    return None if seconds is None else round(float(seconds) * 1000)


def _credited(records: Rows, drivers: Drivers, *needed: str) -> list[tuple[uuid.UUID, Any]]:
    return [
        (did, r)
        for r in records
        if (did := drivers.get(r.get("driver_number") or -1)) is not None
        and all(r.get(k) is not None for k in needed)
    ]


def lap_rows(records: Rows, drivers: Drivers) -> Rows:
    return [
        {
            "driver_id": did,
            "lap_number": r["lap_number"],
            "lap_time_ms": ms(r.get("lap_duration")),
            "s1_ms": ms(r.get("duration_sector_1")),
            "s2_ms": ms(r.get("duration_sector_2")),
            "s3_ms": ms(r.get("duration_sector_3")),
            "is_pit_out": bool(r.get("is_pit_out_lap")),
        }
        for did, r in _credited(records, drivers, "lap_number")
    ]


def pit_rows(records: Rows, drivers: Drivers) -> Rows:
    return [
        {
            "driver_id": did,
            "lap_number": r["lap_number"],
            "duration_ms": ms(r.get("pit_duration")),
        }
        for did, r in _credited(records, drivers, "lap_number")
    ]


def stint_rows(records: Rows, drivers: Drivers) -> Rows:
    return [
        {
            "driver_id": did,
            "stint_number": r["stint_number"],
            "compound": r.get("compound") or "UNKNOWN",
            "lap_start": r["lap_start"],
            "lap_end": r.get("lap_end"),
        }
        for did, r in _credited(records, drivers, "stint_number", "lap_start")
    ]


async def replace_rows(
    s: AsyncSession,
    model: Any,
    race_session_id: uuid.UUID,
    rows: Sequence[dict[str, Any]],
    number: str = "lap_number",
    **extra: Any,
) -> int:
    """Makes these the session's rows, one for each driver and number, and returns how many. Those
    it no longer has go: withdrawn laps, or laps once credited to the wrong driver. Without rows it
    does nothing, so an outage never empties a session."""
    # The same one listed twice can't be in one statement twice: the last one counts.
    once = {(r["driver_id"], r[number]): r for r in rows}
    if not once:
        return 0
    gone = tuple_(model.driver_id, getattr(model, number)).not_in(once.keys())
    await s.execute(delete(model).where(model.race_session_id == race_session_id, gone))
    for batch in batched(once.values(), ROWS_AT_ONCE, strict=False):
        new = insert(model).values(
            [{"id": uuid7(), "race_session_id": race_session_id, **extra, **r} for r in batch]
        )
        changed = {k: new.excluded[k] for k in batch[0] if k not in ("driver_id", number)}
        await s.execute(
            new.on_conflict_do_update(
                index_elements=["race_session_id", "driver_id", number], set_=changed
            )
        )
    return len(once)
