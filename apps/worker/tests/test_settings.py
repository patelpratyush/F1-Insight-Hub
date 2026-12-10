from f1_worker.settings import WorkerSettings, predictions_weekly_task, standings_task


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
