"""Run the worker once and exit: every cron job that came due since the last run, then the
job queue. For hosting without an always-on worker, such as GitHub Actions on a schedule
(ADR 0005). The last run time is kept in Redis, so a late or skipped run catches up.

    uv run python -m f1_worker.run_due
"""

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import structlog
from arq import Worker, create_pool
from arq.cron import CronJob, next_cron

from f1_worker.settings import WorkerSettings, on_shutdown, on_startup

log = structlog.get_logger()
LAST_RUN_KEY = "f1:run_due:last"
FIRST_RUN_WINDOW = timedelta(minutes=5)


def due_jobs(jobs: Sequence[CronJob], last: datetime, now: datetime) -> list[CronJob]:
    """Jobs whose schedule has a time in (last, now]."""
    return [
        j
        for j in jobs
        if next_cron(
            last,
            month=j.month,
            day=j.day,
            weekday=j.weekday,
            hour=j.hour,
            minute=j.minute,
            second=j.second,
            microsecond=j.microsecond,
        )
        <= now
    ]


async def run_due(now: datetime | None = None) -> int:
    """Returns the number of cron jobs that failed."""
    now = now or datetime.now(UTC)
    ctx: dict[str, object] = {}
    await on_startup(ctx)
    redis = await create_pool(WorkerSettings.redis_settings)
    ctx["redis"] = redis
    failed = 0
    try:
        raw = await redis.get(LAST_RUN_KEY)
        last = datetime.fromisoformat(raw.decode()) if raw else now - FIRST_RUN_WINDOW
        for job in due_jobs(WorkerSettings.cron_jobs, last, now):
            timeout = job.timeout_s or WorkerSettings.job_timeout
            try:
                result = await asyncio.wait_for(job.coroutine(ctx), timeout=float(timeout))
                log.info("cron_done", job=job.name, result=result)
            except Exception as exc:  # one failing job must not block the others
                failed += 1
                log.error("cron_failed", job=job.name, error=repr(exc))
        await redis.set(LAST_RUN_KEY, now.isoformat())
    finally:
        await on_shutdown(ctx)
        await redis.aclose()
    # Then whatever the jobs (or the api) queued: telemetry, predictions, deliveries, purges.
    worker = Worker(
        functions=WorkerSettings.functions,
        on_startup=on_startup,
        on_shutdown=on_shutdown,
        redis_settings=WorkerSettings.redis_settings,
        max_tries=WorkerSettings.max_tries,
        job_timeout=WorkerSettings.job_timeout,
        burst=True,
        handle_signals=False,
    )
    try:
        await worker.async_run()
    finally:
        await worker.close()
    return failed


if __name__ == "__main__":
    raise SystemExit(1 if asyncio.run(run_due()) else 0)
