"""After a session: persist laps, pit stops and stints from OpenF1, then let Redis expire."""

import uuid
from typing import Any, Protocol

from f1_db.base import utcnow
from f1_db.models import LapRecord, PitStop, RaceSession, Stint

from f1_worker.jobs.entrants import drivers_by_number
from f1_worker.jobs.session_rows import SOURCE, lap_rows, pit_rows, replace_rows, stint_rows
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
            laps = lap_rows(await source.records("laps", key), drivers)
            stops = pit_rows(await source.records("pit", key), drivers)
            tyres = stint_rows(await source.records("stints", key), drivers)
            written = await replace_rows(s, LapRecord, rs.id, laps, **made)
            written += await replace_rows(s, PitStop, rs.id, stops, **made)
            written += await replace_rows(s, Stint, rs.id, tyres, "stint_number", **made)
            await s.commit()
        base = f"live:{key}"
        for suffix in ("", ":state", ":seq", ":seen", ":cursor"):
            await ctx["redis"].expire(f"{base}{suffix}", REDIS_TTL_SECONDS)
        run.rows = written
        return written
