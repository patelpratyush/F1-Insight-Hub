import asyncio
import time
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
import pytest
from f1_core.ids import uuid7
from f1_db.base import utcnow
from f1_db.models import (
    IngestionRun,
    PredictionRun,
    Race,
    RaceSession,
    Season,
    TelemetryIndex,
    TelemetryStatus,
)
from f1_worker import run_once, settings
from f1_worker.jobs.session_rows import IncompleteAnswerError
from f1_worker.run_once import JOBS, Job, NoQueue, Outcome, attempt, run_due
from f1_worker.sources.jolpica import ParsedRace, ParsedResult
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

Factory = async_sessionmaker[AsyncSession]
NOW = datetime(2026, 7, 5, 18, tzinfo=UTC)


@pytest.fixture
def ctx(session_factory: Factory) -> dict[str, Any]:
    return {
        "session_factory": session_factory,
        "redis": NoQueue(),
        "store": None,
        "deadline": time.monotonic() + 1000,
    }


@pytest.fixture(autouse=True)
async def clean(session_factory: Factory) -> None:
    async with session_factory() as s, s.begin():
        await s.execute(text("truncate ingestion_runs, telemetry_status, telemetry_index, stints"))


async def ran(f: Factory, job: str, at: datetime, status: str = "success") -> None:
    async with f() as s, s.begin():
        s.add(IngestionRun(job=job, status=status, started_at=at, finished_at=at))


async def session_at(
    f: Factory, race_id: uuid.UUID, kind: str, at: datetime, status: str = "finished"
) -> uuid.UUID:
    async with f() as s, s.begin():
        row = RaceSession(id=uuid7(), race_id=race_id, type=kind, starts_at=at, status=status)
        s.add(row)
        return row.id


def test_every_periodic_job_of_the_worker_has_a_counterpart() -> None:
    ticks = {c.coroutine.__qualname__ for c in settings.WorkerSettings.cron_jobs}
    covered = {
        "standings_task": "standings",
        "tick_sessions": "sessions",
        "calendar_task": "calendar",
        "constructors_task": "constructors",
        "entry_list_task": "entry_list",
        "results_task": "results",
        "telemetry_backfill_task": "telemetry",
        "weather_task": "weather",
        "predictions_weekly_task": "predictions",
        "tick_fantasy": "fantasy",
        "news_task": "news",
        "notify_tick_task": "notifications",
        "notify_deliver_task": "notifications",
        "backup_task": "backup",
        "account_purge_sweep_task": "account_purge",
    }
    assert ticks == set(covered)
    assert set(covered.values()) <= {j.name for j in JOBS}


async def test_a_second_run_waits_and_a_dead_ones_lease_runs_out(session_factory: Factory) -> None:
    first = await run_once.take_lease(session_factory, 25)
    assert first is not None
    assert await run_once.take_lease(session_factory, 25) is None
    await run_once.end_lease(session_factory, first, [Outcome("news", "failed", "x")])
    again = await run_once.take_lease(session_factory, 25)
    assert again is not None
    async with session_factory() as s, s.begin():
        row = await s.get_one(IngestionRun, again)
        row.started_at = utcnow() - timedelta(minutes=31)
        done = await s.get_one(IngestionRun, first)
        assert (done.status, done.error) == ("failed", "failed: news")
    assert await run_once.take_lease(session_factory, 25) is not None
    async with session_factory() as s:
        assert (await s.get_one(IngestionRun, again)).error == "stopped before it finished"


async def test_of_runs_that_start_at_the_same_moment_one_works(session_factory: Factory) -> None:
    """GitHub's schedule, the timer and a hand on another computer: the database decides."""
    for _ in range(5):
        leases = await asyncio.gather(*(run_once.take_lease(session_factory, 25) for _ in range(8)))
        [only] = [lease for lease in leases if lease is not None]
        await run_once.end_lease(session_factory, only, [])


async def test_standings_are_asked_for_often_only_after_a_race(
    ctx: dict[str, Any], seed_races: Any
) -> None:
    f = ctx["session_factory"]
    ids = await seed_races({(2026, 1): {}})
    due = next(j for j in JOBS if j.name == "standings").due
    assert await due(ctx, NOW) == "never run"
    await ran(f, "standings", NOW - timedelta(hours=2))
    assert await due(ctx, NOW) is None  # no race yet
    await session_at(f, ids[(2026, 1)], "R", NOW - timedelta(hours=4))
    assert await due(ctx, NOW) == "last done 2 h ago"
    assert await due(ctx, NOW + timedelta(days=5)) is not None
    await ran(f, "standings", NOW + timedelta(days=5))
    assert await due(ctx, NOW + timedelta(days=5, hours=3)) is None


async def test_failed_runs_do_not_count_as_done(ctx: dict[str, Any]) -> None:
    await ran(ctx["session_factory"], "calendar", NOW - timedelta(hours=1), "failed")
    due = next(j for j in JOBS if j.name == "calendar").due
    assert await due(ctx, NOW) == "never run"


async def test_predictions_follow_race_week_practice_and_qualifying(
    ctx: dict[str, Any], seed_races: Any
) -> None:
    f = ctx["session_factory"]
    race_id = (await seed_races({(2026, 1): {}}))[(2026, 1)]
    async with f() as s, s.begin():
        race = await s.get_one(Race, race_id)
        race.race_date = NOW.date()
    midnight = NOW.replace(hour=0)
    await session_at(f, race_id, "FP3", midnight - timedelta(hours=13))
    await session_at(f, race_id, "Q", midnight - timedelta(hours=9))

    async def due(at: datetime) -> str | None:
        return await run_once.predictions_due(ctx, at)

    async def predicted(at: datetime) -> None:
        async with f() as s, s.begin():
            await s.execute(
                text(
                    "insert into prediction_runs (id, race_id, model_version, seed, inputs_json,"
                    " output_json, created_at) values (:i, :r, 'v', 1, '{}', '{}', :at)"
                ),
                {"i": uuid7(), "r": race_id, "at": at},
            )

    assert await due(midnight - timedelta(days=6)) is None
    assert "race week" in (await due(midnight - timedelta(days=4)) or "")
    await predicted(midnight - timedelta(days=4))
    assert await due(midnight - timedelta(days=3)) is None
    assert "FP3" in (await due(midnight - timedelta(hours=9, minutes=30)) or "")
    assert "Q" in (await due(midnight - timedelta(hours=5)) or "")
    await predicted(midnight - timedelta(hours=5))
    assert await due(midnight) is None


async def test_laps_are_fetched_once_openf1_can_match_the_session(
    ctx: dict[str, Any], seed_races: Any
) -> None:
    f = ctx["session_factory"]
    race_id = (await seed_races({(2026, 1): {}}))[(2026, 1)]
    start = utcnow() - timedelta(hours=5)
    sid = await session_at(f, race_id, "R", start)
    await session_at(f, race_id, "FP1", utcnow() - timedelta(minutes=20))  # still too fresh

    class OpenF1:
        asked: list[str] = []  # noqa: RUF012

        async def sessions(self, _year: int) -> list[dict[str, Any]]:
            return [{"session_name": "Race", "session_key": 77, "date_start": start.isoformat()}]

        async def records(self, endpoint: str, key: int) -> list[dict[str, Any]]:
            self.asked.append(f"{endpoint}/{key}")
            return []

    ctx["openf1"] = OpenF1()
    assert await run_once.laps_due(ctx, utcnow()) == "1 session(s) without tyre stints"
    await run_once.run_laps(ctx)
    assert OpenF1.asked == ["drivers/77", "laps/77", "pit/77", "stints/77"]
    async with f() as s:
        assert (await s.get_one(RaceSession, sid)).openf1_session_key == 77


def job(run: Any, timeout: float = 5) -> Job:
    return Job("j", timeout, run_once.always, run)


async def test_passing_trouble_is_retried_and_mistakes_are_not(ctx: dict[str, Any]) -> None:
    calls = 0

    async def flaky(_: Any) -> int:
        nonlocal calls
        calls += 1
        if calls < 3:
            raise httpx.ConnectError("down")
        return 9

    out = await attempt(job(flaky), ctx, base_delay=0)
    assert (out.status, out.detail, calls) == ("ok", "9", 3)

    async def wrong(_: Any) -> int:
        nonlocal calls
        calls += 1
        raise ValueError("password hunter2 at postgresql://u:hunter2@host/db")

    calls = 0
    out = await attempt(job(wrong), ctx, "hunter2", base_delay=0)
    assert (out.status, calls) == ("failed", 1)
    assert "hunter2" not in out.detail

    request = httpx.Request("GET", "http://x")

    async def missing(_: Any) -> int:
        nonlocal calls
        calls += 1
        raise httpx.HTTPStatusError(
            "404", request=request, response=httpx.Response(404, request=request)
        )

    calls = 0
    assert (await attempt(job(missing), ctx, base_delay=0)).status == "failed" and calls == 1


async def test_a_slow_job_is_stopped_and_the_rest_still_run(
    ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    async def slow(_: Any) -> int:
        await asyncio.sleep(30)
        return 0

    async def fine(_: Any) -> int:
        return 1

    async def not_due(_c: Any, _n: datetime) -> None:
        return None

    monkeypatch.setattr(run_once, "ATTEMPTS", 1)
    monkeypatch.setattr(
        run_once,
        "JOBS",
        (
            Job("slow", 0.05, run_once.always, slow),
            Job("idle", 5, not_due, fine),
            Job("fine", 5, run_once.always, fine),
        ),
    )
    assert [(o.job, o.status) for o in await run_due(ctx)] == [("slow", "failed"), ("fine", "ok")]
    assert [o.job for o in await run_due(ctx, only={"idle"})] == ["idle"]
    assert {o.status for o in await run_due(ctx, dry_run=True)} == {"skipped"}
    ctx["deadline"] = time.monotonic() + 1
    assert {o.status for o in await run_due(ctx)} == {"skipped"}
    text_ = run_once.report([Outcome("a", "failed", "x|y")], [("news", "never")])
    assert "| a | **failed** | x/y | 0 |" in text_ and "| news | never |" in text_


async def test_finds_the_sessions_worth_fetching_again(
    ctx: dict[str, Any], seed_races: Any
) -> None:
    f = ctx["session_factory"]
    ids = await seed_races({(2025, 1): {"R": [("a", "t", 1, "Finished")]}, (2025, 2): {}})
    sessions = {}
    for name, rnd, key, status in (
        ("old", 1, "a.v1.parquet", "ready"),
        ("new", 2, "b.v2.parquet", "ready"),
        ("bad", 2, None, "failed"),
    ):
        kind = "Q" if name != "bad" else "SPRINT"
        sid = sessions[name] = await session_at(f, ids[(2025, rnd)], kind, NOW)
        async with f() as s, s.begin():
            driver = (await s.execute(text("select id from drivers limit 1"))).scalar_one()
            s.add(TelemetryStatus(race_session_id=sid, status=status, updated_at=NOW))
            await s.flush()
            if key:
                s.add(
                    TelemetryIndex(
                        race_session_id=sid,
                        driver_id=driver,
                        lap_number=1,
                        object_key=key,
                        points=500,
                        quality="good",
                        lap_time_ms=90000,
                    )
                )
    find = run_once.sessions_to_reprocess
    assert await find(f, "outdated", 2025, [1, 2]) == [sessions["old"]]
    assert await find(f, "outdated", 2025, [2]) == []
    assert await find(f, "failed", 2025, [1, 2]) == [sessions["bad"]]
    assert set(await find(f, "laps", 2025, [1, 2])) == set(sessions.values())
    async with f() as s, s.begin():
        s.add(Season(year=2026))
    # Once 2025 is a past season its v2 files may name the wrong driver.
    assert await find(f, "outdated", 2025, [1, 2]) == [sessions["old"], sessions["new"]]

    never = await session_at(f, ids[(2025, 1)], "R", NOW)
    assert await find(f, "missing", 2025, [1, 2]) == [never]
    assert await find(f, "missing", 2025, [2]) == []

    class Broken:
        async def load(self, *_: Any) -> Any:
            raise RuntimeError("OpenF1 is down")

    ctx |= {"reprocess": [sessions["old"]], "store": object(), "telemetry_loader": Broken()}
    with pytest.raises(RuntimeError):
        await run_once.run_telemetry(ctx)
    async with f() as s:  # what could be read before still can be
        status = await s.scalar(
            select(TelemetryStatus.status).where(TelemetryStatus.race_session_id == sessions["old"])
        )
    assert status == "ready"


class OneSeason:
    """Jolpica with a season of three rounds, the last still to come."""

    def __init__(self) -> None:
        self.asked: list[int] = []

    async def calendar(self, year: int) -> list[ParsedRace]:
        when = [date(year, 3, 9), date(year, 3, 23), utcnow().date() + timedelta(days=30)]
        return [
            ParsedRace(n, f"GP {n}", f"c{n}", "C", "L", "X", 1.0, 1.0, d, {})
            for n, d in enumerate(when, 1)
        ]

    async def results(self, _year: int, rnd: int, kind: str = "R") -> list[ParsedResult]:
        if kind == "R":
            self.asked.append(rnd)
        return [
            ParsedResult(kind, d, d[:3].upper(), "A", d, n, None, t, t, None, n, n, "Finished",
                         Decimal(1), None)
            for n, (d, t) in enumerate((("albon", "williams"), ("gasly", "alpine")), 1)
        ]  # fmt: skip

    async def qualifying(self, year: int, rnd: int) -> list[ParsedResult]:
        return await self.results(year, rnd, "Q")

    async def none(self, *_: int) -> list[Any]:
        return []

    sprint = driver_standings = constructor_standings = none


async def test_a_past_season_is_fetched_whole_and_only_once(
    ctx: dict[str, Any], session_factory: Factory
) -> None:
    async with session_factory() as s, s.begin():
        await s.execute(text("truncate prediction_runs, races, seasons, circuits cascade"))
    source = OneSeason()
    ctx |= {"jolpica": source, "season": 2024}
    [done] = await run_due(ctx, {"season"})
    assert (done.status, done.detail) == ("ok", "2")
    assert source.asked == [1, 2]  # in order, and not the race still to come
    async with session_factory() as s:
        runs = set(await s.scalars(select(PredictionRun.id)))
    assert len(runs) == 2
    await run_due(ctx, {"season"})
    assert source.asked == [1, 2]
    async with session_factory() as s:
        assert set(await s.scalars(select(PredictionRun.id))) == runs  # none made again


def test_arguments() -> None:
    args = run_once._arguments(["--only", "news, standings"])
    assert args.only == {"news", "standings"}
    assert run_once.parse_rounds("1-3,7") == [1, 2, 3, 7]
    with pytest.raises(SystemExit):
        run_once._arguments(["--only", "nonsense"])


async def test_a_session_that_cant_be_processed_doesnt_stop_the_rest(
    monkeypatch: pytest.MonkeyPatch, ctx: dict[str, Any]
) -> None:
    tried: list[int] = []

    async def task(_ctx: object, sid: int) -> None:
        tried.append(sid)
        if sid in bad:
            raise bad[sid]

    monkeypatch.setattr("f1_worker.settings.telemetry_task", task)
    ctx |= {"reprocess": [1, 2, 3, 4, 5]}
    bad: dict[int, Exception] = {2: ValueError("no laps")}
    with pytest.raises(ValueError, match="no laps"):
        await run_once.run_telemetry(ctx)
    assert tried == [1, 2, 3, 4, 5]

    tried.clear()
    bad = {2: httpx.ConnectError("OpenF1 is down")}
    with pytest.raises(httpx.ConnectError):
        await run_once.run_telemetry(ctx)
    assert tried == [1, 2]

    # What OpenF1 hasn't got is said, and only that.
    tried.clear()
    bad = {2: IncompleteAnswerError("2025/17/Q: no laps")}
    telemetry = next(j for j in run_once.JOBS if j.name == "telemetry")
    out = await attempt(telemetry, ctx)
    assert (out.status, out.detail) == ("ok", "4; not available: 2025/17/Q: no laps")
    assert tried == [1, 2, 3, 4, 5]

    # Next to a real failure it hides nothing.
    bad[4] = ValueError("ours")
    out = await attempt(telemetry, ctx)
    assert (out.status, out.detail) == ("failed", "ValueError: ours")

    # And all of them missing isn't taken at its word.
    bad = {n: IncompleteAnswerError("no laps") for n in range(1, 6)}
    assert (await attempt(telemetry, ctx)).status == "failed"


async def test_results_of_certain_rounds_are_fetched_again(
    monkeypatch: pytest.MonkeyPatch, ctx: dict[str, Any], seed_races: Any
) -> None:
    f = ctx["session_factory"]
    await seed_races({(2025, 6): {}, (2025, 9): {}, (2025, 10): {}})
    asked: list[tuple[int, int]] = []

    async def ingest(_f: object, _source: object, season: int, rnd: int) -> int:
        asked.append((season, rnd))
        return 1

    monkeypatch.setattr(settings, "ingest_results", ingest)
    ctx |= {"jolpica": None, "rounds": await run_once.raced_rounds(f, 2025, [6, 9, 30])}
    assert await settings.results_task(ctx) == 2 and asked == [(2025, 6), (2025, 9)]
    ctx["rounds"] = []  # none of those asked for: not the usual ones instead
    assert await settings.results_task(ctx) == 0


async def test_no_session_is_started_that_the_run_cant_finish(
    monkeypatch: pytest.MonkeyPatch, ctx: dict[str, Any]
) -> None:
    clock = [1000.0]
    done: list[int] = []

    async def needing(*_a: object, **_kw: object) -> list[int]:
        return [len(done)]

    async def takes_ten_minutes(_ctx: object, sid: int) -> None:
        clock[0] += 600
        done.append(sid)

    monkeypatch.setattr("f1_worker.run_once.time.monotonic", lambda: clock[0])
    monkeypatch.setattr(run_once, "sessions_needing_telemetry", needing)
    monkeypatch.setattr("f1_worker.settings.telemetry_task", takes_ten_minutes)
    ctx |= {"deadline": 1000.0 + 26 * 60}
    # After two there are 6 minutes left, and they take 10.
    assert await run_once.run_telemetry(ctx) == 2
    assert clock[0] <= ctx["deadline"]
