"""After a session: persist laps, pit stops and stints from OpenF1, then let Redis expire."""

import uuid
from typing import Any, Protocol

from f1_db.base import utcnow
from f1_db.models import LapRecord, PitStop, RaceSession, Stint

from f1_worker.jobs.entrants import drivers_by_number
from f1_worker.jobs.session_rows import (
    SOURCE,
    IncompleteAnswerError,
    check_complete,
    forget_wrong_drivers,
    lap_rows,
    pit_rows,
    put_rows,
    stint_rows,
)
from f1_worker.runs import record_run

REDIS_TTL_SECONDS = 6 * 3600


class RecordSource(Protocol):
    async def records(self, endpoint: str, session_key: int) -> list[dict[str, Any]]: ...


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
            made: dict[str, Any] = {"source": SOURCE, "ingested_at": utcnow()}
            records = {k: await source.records(k, key) for k in ("laps", "pit", "stints")}
            try:
                check_complete(records["laps"], records["stints"])
            except IncompleteAnswerError as exc:
                raise IncompleteAnswerError(f"{rs.type} of {rs.starts_at:%Y-%m-%d}: {exc}") from exc
            laps = lap_rows(records["laps"], drivers)
            tables = (LapRecord, PitStop, Stint)
            await forget_wrong_drivers(s, rs.id, rs.race_id, laps, drivers, tables)
            written = await put_rows(s, LapRecord, rs.id, laps, **made)
            written += await put_rows(s, PitStop, rs.id, pit_rows(records["pit"], drivers), **made)
            tyres = stint_rows(records["stints"], drivers)
            written += await put_rows(s, Stint, rs.id, tyres, "stint_number", **made)
            await s.commit()
        base = f"live:{key}"
        for suffix in ("", ":state", ":seq", ":seen", ":cursor"):
            await ctx["redis"].expire(f"{base}{suffix}", REDIS_TTL_SECONDS)
        run.rows = written
        return written
