"""Enqueue telemetry processing for past sessions.

    uv run python apps/worker/scripts/backfill_telemetry.py --season 2025 --rounds 1-24 [--force]

Enqueues `telemetry_task` for each finished R/Q/SPRINT/SQ session in those rounds (2023+).
Safe to re-run: sessions already `ready`, or still `processing`, are skipped, and the arq job id
`telemetry:<session id>` dedups anything already queued. `--force` reprocesses: it deletes the
session's index and status rows first (not the stored objects: those are immutable, so existing
files are reused).

Jobs are spaced STAGGER_S apart: each job paces itself to OpenF1's free 30 requests/min, so
several running at once would trip 429s. A full season (~90 sessions) takes about 4.5 hours.

Env: DATABASE_URL, REDIS_URL (the worker's queue).
"""

import argparse
import asyncio
import os
import sys
import uuid
from collections.abc import Callable
from typing import Any, Protocol

from arq import create_pool
from arq.connections import RedisSettings
from f1_db.models import Race, RaceSession, Season, TelemetryIndex, TelemetryStatus
from f1_db.session import make_engine, make_session_factory
from f1_worker.jobs.telemetry import TELEMETRY_TYPES
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

STAGGER_S = 180  # one session takes ~2.5 min of paced OpenF1 requests


class Queue(Protocol):
    async def enqueue_job(self, function: str, *args: Any, **kwargs: Any) -> Any: ...


def parse_rounds(raw: str) -> list[int]:
    """ "1-3,7" -> [1, 2, 3, 7]."""
    out: list[int] = []
    for part in raw.split(","):
        lo, _, hi = part.strip().partition("-")
        out.extend(range(int(lo), int(hi or lo) + 1))
    return sorted(set(out))


async def select_sessions(
    session_factory: async_sessionmaker[AsyncSession], season: int, rounds: list[int], force: bool
) -> list[uuid.UUID]:
    async with session_factory() as s:
        rows = (
            await s.execute(
                select(RaceSession.id, TelemetryStatus.status)
                .join(Race, Race.id == RaceSession.race_id)
                .join(Season, Season.id == Race.season_id)
                .outerjoin(TelemetryStatus, TelemetryStatus.race_session_id == RaceSession.id)
                .where(
                    Season.year == season,
                    Race.round.in_(rounds),
                    RaceSession.status == "finished",
                    RaceSession.type.in_(TELEMETRY_TYPES),
                )
                .order_by(RaceSession.starts_at)
            )
        ).all()
        if force:
            ids = [sid for sid, _ in rows]
            for model in (TelemetryIndex, TelemetryStatus):
                await s.execute(delete(model).where(model.race_session_id.in_(ids)))
            await s.commit()
            return ids
        return [sid for sid, status in rows if status not in ("ready", "processing")]


async def enqueue(queue: Queue, ids: list[uuid.UUID], progress: Callable[[int, int], None]) -> int:
    for i, sid in enumerate(ids):
        await queue.enqueue_job(
            "telemetry_task", sid, _job_id=f"telemetry:{sid}", _defer_by=i * STAGGER_S
        )
        progress(i + 1, len(ids))
    return len(ids)


def _bar(done: int, total: int) -> None:
    width = 30
    filled = width * done // total
    end = "\n" if done == total else ""
    print(
        f"\r[{'#' * filled}{'.' * (width - filled)}] {done}/{total} enqueued", end=end, flush=True
    )


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--season", type=int, required=True)
    parser.add_argument("--rounds", default="1-30", help="e.g. 1-24 or 1,3,5-7")
    parser.add_argument("--force", action="store_true", help="reprocess ready sessions too")
    args = parser.parse_args()
    engine = make_engine(os.environ["DATABASE_URL"])
    try:
        ids = await select_sessions(
            make_session_factory(engine), args.season, parse_rounds(args.rounds), args.force
        )
    finally:
        await engine.dispose()
    if not ids:
        print("nothing to do")
        return 0
    queue = await create_pool(RedisSettings.from_dsn(os.environ["REDIS_URL"]))
    try:
        n = await enqueue(queue, ids, _bar)
    finally:
        await queue.aclose()
    hours = (n - 1) * STAGGER_S / 3600
    print(f"{n} sessions queued; the last starts in about {hours:.1f} h")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
