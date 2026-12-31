import pytest
from f1_worker.settings import (
    Config,
    WorkerSettings,
    news_task,
    notify_deliver_task,
    notify_tick_task,
    predictions_weekly_task,
    standings_task,
)


def test_standings_scheduled_every_30_minutes_and_unique() -> None:
    job = next(j for j in WorkerSettings.cron_jobs if j.coroutine is standings_task)
    assert job.minute == {0, 30}
    assert job.unique is True


def test_standings_registered_as_function() -> None:
    assert standings_task in WorkerSettings.functions


def test_predictions_run_on_tuesday_and_task_is_registered() -> None:
    job = next(j for j in WorkerSettings.cron_jobs if j.coroutine is predictions_weekly_task)
    assert job.weekday == {1}
    assert "predictions_task" in {getattr(f, "name", "") for f in WorkerSettings.functions}


def test_fantasy_tick_every_5_minutes() -> None:
    from f1_worker.jobs.fantasy_scoring import tick_fantasy

    job = next(j for j in WorkerSettings.cron_jobs if j.coroutine is tick_fantasy)
    assert job.minute == set(range(0, 60, 5)) and job.unique is True


def test_news_scheduled_every_10_minutes_and_unique() -> None:
    job = next(j for j in WorkerSettings.cron_jobs if j.coroutine is news_task)
    assert job.minute == {0, 10, 20, 30, 40, 50}
    assert job.unique is True


def test_notifications_tick_and_sweep_every_minute() -> None:
    for task in (notify_tick_task, notify_deliver_task):
        job = next(j for j in WorkerSettings.cron_jobs if j.coroutine is task)
        assert job.minute is None and job.unique is True
    assert notify_deliver_task in WorkerSettings.functions


def test_account_purge_registered_with_a_daily_safety_net() -> None:
    from f1_worker.settings import account_purge_sweep_task, account_purge_task

    assert account_purge_task in WorkerSettings.functions
    job = next(j for j in WorkerSettings.cron_jobs if j.coroutine is account_purge_sweep_task)
    assert job.hour == {5} and job.minute == {15} and job.unique is True


def test_redis_can_be_switched_off_by_name(monkeypatch: pytest.MonkeyPatch) -> None:
    for value in ("off", "OFF ", ""):
        monkeypatch.setenv("REDIS_URL", value)
        assert Config().redis_url == ""
