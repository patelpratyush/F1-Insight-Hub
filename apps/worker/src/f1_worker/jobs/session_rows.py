"""What OpenF1 lists for one session (laps, stops, tyres) as rows, written in few statements."""

import uuid
from collections.abc import Mapping, Sequence
from itertools import batched
from typing import Any

import structlog
from f1_core.ids import uuid7
from f1_db.models import LapRecord, SessionResult
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

SOURCE = "openf1"
UNKNOWN = "UNKNOWN"  # a stint whose tyre OpenF1 doesn't name
ROWS_AT_ONCE = 1000  # Postgres takes 32767 values in one statement
Drivers = Mapping[int, uuid.UUID]
Rows = list[dict[str, Any]]

log = structlog.get_logger()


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
            "compound": r.get("compound") or UNKNOWN,
            "lap_start": r["lap_start"],
            "lap_end": r.get("lap_end"),
        }
        for did, r in _credited(records, drivers, "stint_number", "lap_start")
    ]


class IncompleteAnswerError(Exception):
    """OpenF1 hasn't got all of a session: a list is empty or cut short. Not a mistake of ours, and
    it says nothing about other sessions."""


NO_LAPS = "OpenF1 has no laps for this session"


def check_complete(laps: Rows, stints: Rows) -> None:
    """The tyre list says which laps each driver did. Both lists come from separate requests and
    agree to the lap, so a difference means that something is missing."""
    ends: list[dict[int, int]] = [{}, {}]
    for end, records, key in zip(ends, (laps, stints), ("lap_number", "lap_end"), strict=True):
        for r in records:
            if (n := r.get("driver_number")) is not None:
                end[n] = max(end.get(n, 0), r.get(key) or 0)
    done, on_tyres = ends
    if not on_tyres:  # published later than the laps
        return
    if not done:
        raise IncompleteAnswerError(NO_LAPS)
    short = sorted(
        n
        for n in {*done, *on_tyres}
        if max(done.get(n, 0), on_tyres.get(n, 0)) > 2
        and (n not in done or n not in on_tyres or on_tyres[n] - done[n] > 2)
    )
    if short:
        raise IncompleteAnswerError(f"OpenF1's laps and tyres don't agree for cars {short}")


async def forget_wrong_drivers(
    s: AsyncSession,
    race_session_id: uuid.UUID,
    race_id: uuid.UUID,
    laps: Rows,
    drivers: Drivers,
    models: Sequence[Any],
) -> None:
    """Removes what this session holds under a driver who wasn't in that car. That takes proof: the
    driver has no result in this race and isn't on the entry list, or most of their laps, equal to
    the millisecond, turn out to be someone else's. A driver or lap that OpenF1 merely doesn't
    mention stays: an answer can be incomplete."""
    times = ("lap_number", "lap_time_ms", "s1_ms", "s2_ms", "s3_ms")
    now: dict[tuple[Any, ...], set[uuid.UUID]] = {}
    for r in laps:
        now.setdefault(tuple(r[k] for k in times), set()).add(r["driver_id"])
    held: dict[uuid.UUID, list[tuple[Any, ...]]] = {}
    columns = [getattr(LapRecord, k) for k in times]
    known = select(LapRecord.driver_id, *columns).where(
        LapRecord.race_session_id == race_session_id
    )
    for did, *lap in (await s.execute(known)).all():
        held.setdefault(did, []).append(tuple(lap))
    results = select(SessionResult.driver_id).where(SessionResult.race_id == race_id)
    racing = set(await s.scalars(results))
    wrong = set()
    for did, own in held.items():
        timed = [lap for lap in own if lap[1] is not None]
        others = sum(did not in who for lap in timed if (who := now.get(lap)))
        absent = bool(racing) and did not in racing and did not in drivers.values()
        if absent or others >= max(2, len(timed) / 2):
            wrong.add(did)
    if wrong:
        log.warning("wrong_drivers_removed", session=str(race_session_id), drivers=len(wrong))
        for model in models:
            await s.execute(
                delete(model).where(
                    model.race_session_id == race_session_id, model.driver_id.in_(wrong)
                )
            )


async def put_rows(
    s: AsyncSession,
    model: Any,
    race_session_id: uuid.UUID,
    rows: Sequence[dict[str, Any]],
    number: str = "lap_number",
    **extra: Any,
) -> int:
    """Adds these rows, one for each driver and number, or updates the ones there are, and returns
    how many. Removes nothing, and a value that is missing now doesn't replace a known one."""
    # The same one listed twice can't be in one statement twice: the last one counts.
    once = {(r["driver_id"], r[number]): r for r in rows}
    for batch in batched(once.values(), ROWS_AT_ONCE, strict=False):
        new = insert(model).values(
            [{"id": uuid7(), "race_session_id": race_session_id, **extra, **r} for r in batch]
        )
        changed = {
            k: func.coalesce(
                func.nullif(new.excluded[k], UNKNOWN) if k == "compound" else new.excluded[k],
                getattr(model, k),
            )
            for k in batch[0]
            if k not in ("driver_id", number)
        }
        await s.execute(
            new.on_conflict_do_update(
                index_elements=["race_session_id", "driver_id", number], set_=changed
            )
        )
    return len(once)
