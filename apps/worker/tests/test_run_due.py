from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from arq import cron
from arq.cron import CronJob
from f1_worker.run_due import due_jobs
from f1_worker.settings import WorkerSettings


async def job(ctx: dict[str, object]) -> None: ...


def names(jobs: Sequence[CronJob]) -> list[str]:
    return [j.name for j in jobs]


def test_runs_every_job_that_came_due_since_the_last_run() -> None:
    every_minute = cron(job, name="minute")
    hourly_20 = cron(job, name="hourly", minute={20})
    nightly = cron(job, name="nightly", hour={2}, minute={15})
    last = datetime(2026, 12, 30, 2, 10, tzinfo=UTC)
    assert names(
        due_jobs([every_minute, hourly_20, nightly], last, last + timedelta(minutes=5))
    ) == ["minute"]
    # a late run (GitHub schedules drift) still catches the 02:15 and 02:20 jobs
    assert names(
        due_jobs([every_minute, hourly_20, nightly], last, last + timedelta(minutes=12))
    ) == [
        "minute",
        "hourly",
        "nightly",
    ]


def test_nothing_is_due_twice_and_nothing_before_the_first_run() -> None:
    nightly = cron(job, name="nightly", hour={2}, minute={15})
    now = datetime(2026, 12, 30, 2, 16, tzinfo=UTC)
    assert due_jobs([nightly], now, now) == []


def test_every_worker_cron_job_is_known() -> None:
    week = datetime(2026, 12, 28, tzinfo=UTC)  # a Monday
    due = names(due_jobs(WorkerSettings.cron_jobs, week, week + timedelta(days=7)))
    assert sorted(due) == sorted(j.name for j in WorkerSettings.cron_jobs)
