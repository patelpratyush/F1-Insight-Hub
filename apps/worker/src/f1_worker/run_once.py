"""Do whatever is due, once, and exit. For hosts with a scheduler instead of an always-on worker.

    uv run python -m f1_worker.run_once                         # everything that is due
    uv run python -m f1_worker.run_once --only standings,news   # these, due or not
    uv run python -m f1_worker.run_once --reprocess outdated --season 2025 --rounds 1-3
    uv run python -m f1_worker.run_once --reprocess season --season 2025  # all of it
    uv run python -m f1_worker.run_once --dry-run               # say what is due, change nothing

What is due is worked out from the database, never from the clock alone, so a run that comes late,
twice or not at all leaves nothing behind: the next one catches up. Every job is an upsert. One
run at a time holds a lease in `ingestion_runs`; it expires by itself if a run is killed.

Live timing needs the always-on worker (`f1_worker.settings`) and Redis, and isn't done here.
"""

import argparse
import asyncio
import os
import random
import sys
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import structlog
from f1_db.base import utcnow
from f1_db.models import (
    IngestionRun,
    PredictionRun,
    Race,
    RaceSession,
    Season,
    SessionResult,
    Stint,
    TelemetryIndex,
    TelemetryStatus,
)
from sqlalchemy import exists, func, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from f1_worker import settings
from f1_worker.jobs.backup import redact
from f1_worker.jobs.calendar import ingest_calendar
from f1_worker.jobs.constructors import ingest_constructor_standings
from f1_worker.jobs.fantasy_scoring import tick_fantasy
from f1_worker.jobs.live_flush import flush_live_session
from f1_worker.jobs.predictions import create_prediction_run, next_race_id
from f1_worker.jobs.ratings import rebuild_ratings
from f1_worker.jobs.results import ingest_results
from f1_worker.jobs.session_rows import IncompleteAnswerError
from f1_worker.jobs.standings import ingest_driver_standings
from f1_worker.jobs.telemetry import KEY_SUFFIX, TELEMETRY_TYPES, sessions_needing_telemetry
from f1_worker.resilience import CircuitOpenError
from f1_worker.runs import record_run
from f1_worker.scheduling import (
    FLUSH_DELAY,
    PREDICT_AFTER,
    PREDICT_DELAY,
    match_session_key,
    races_needing_weather,
    rounds_needing_results,
    rounds_to_recheck,
    tick_sessions,
)

log = structlog.get_logger()

Factory = async_sessionmaker[AsyncSession]
Ctx = dict[str, Any]

LEASE = "scheduled_run"
ATTEMPTS = 3
RACE_WEEK = timedelta(days=4)  # after a race the standings can still be corrected
LAPS_WINDOW = timedelta(days=60)
TRANSIENT = (httpx.TransportError, httpx.HTTPStatusError, TimeoutError, OSError, DBAPIError)


class NoQueue:
    """Stands in for Redis. Jobs that would be queued are found in the database instead."""

    async def enqueue_job(self, *_args: Any, **_kwargs: Any) -> None:
        return None

    async def expire(self, *_args: Any) -> None:
        return None


@dataclass
class Outcome:
    job: str
    status: str  # ok | failed | skipped
    detail: str
    seconds: float = 0.0


@dataclass(frozen=True)
class Job:
    name: str
    timeout_s: float
    due: Callable[[Ctx, datetime], Awaitable[str | None]]  # why it is due, or None
    run: Callable[[Ctx], Awaitable[Any]]


async def last_success(f: Factory, job: str) -> datetime | None:
    async with f() as s:
        return (
            await s.execute(
                select(func.max(IngestionRun.finished_at)).where(
                    IngestionRun.job == job, IngestionRun.status == "success"
                )
            )
        ).scalar_one()


async def last_race_end(f: Factory, now: datetime) -> datetime | None:
    async with f() as s:
        return (
            await s.execute(
                select(func.max(RaceSession.starts_at)).where(
                    RaceSession.type.in_(("R", "SPRINT")), RaceSession.starts_at < now
                )
            )
        ).scalar_one()


def older_than(job: str, age: timedelta) -> Callable[[Ctx, datetime], Awaitable[str | None]]:
    async def due(ctx: Ctx, now: datetime) -> str | None:
        last = await last_success(ctx["session_factory"], job)
        if last is None:
            return "never run"
        return f"last done {_ago(now - last)}" if now - last >= age else None

    return due


def follows_races(job: str) -> Callable[[Ctx, datetime], Awaitable[str | None]]:
    """Often in the days after a race, once a day otherwise: the numbers only move with races."""

    async def due(ctx: Ctx, now: datetime) -> str | None:
        race = await last_race_end(ctx["session_factory"], now)
        busy = race is not None and now - race < RACE_WEEK
        return await older_than(job, timedelta(minutes=50 if busy else 22 * 60))(ctx, now)

    return due


async def results_due(ctx: Ctx, now: datetime) -> str | None:
    if late := await rounds_to_recheck(ctx["session_factory"], now):
        return f"{len(late)} round(s) to check for late changes"
    rounds = await rounds_needing_results(ctx["session_factory"], now.year)
    # A round can stay short of the fullest grid for good, so don't ask about it all year.
    recent = await last_race_end(ctx["session_factory"], now)
    if not rounds or (recent and now - recent > timedelta(days=14)):
        fresh = await older_than("results", timedelta(days=7))(ctx, now)
        return f"rounds {rounds} incomplete" if rounds and fresh else None
    return f"rounds {rounds} incomplete"


async def weather_due(ctx: Ctx, now: datetime) -> str | None:
    if not await races_needing_weather(ctx["session_factory"], now.date()):
        return None
    return await older_than("weather", timedelta(hours=5))(ctx, now)


async def sessions_needing_laps(f: Factory, now: datetime, limit: int = 4) -> list[uuid.UUID]:
    """Recent finished sessions with no stints: the laps, stops and tyres were never fetched."""
    async with f() as s:
        rows = await s.execute(
            select(RaceSession.id)
            .where(
                RaceSession.status == "finished",
                RaceSession.starts_at.between(now - LAPS_WINDOW, now - FLUSH_DELAY),
                ~exists().where(Stint.race_session_id == RaceSession.id),
            )
            .order_by(RaceSession.starts_at.desc())
            .limit(limit)
        )
        return list(rows.scalars())


async def laps_due(ctx: Ctx, now: datetime) -> str | None:
    n = len(await sessions_needing_laps(ctx["session_factory"], now))
    return f"{n} session(s) without tyre stints" if n else None


async def run_laps(ctx: Ctx, ids: list[uuid.UUID] | None = None) -> int:
    f: Factory = ctx["session_factory"]
    ids = ids or ctx.get("reprocess") or await sessions_needing_laps(f, utcnow())
    async with f() as s:
        rows = (
            await s.execute(
                select(RaceSession, Season.year)
                .join(Race, Race.id == RaceSession.race_id)
                .join(Season, Season.id == Race.season_id)
                .where(RaceSession.id.in_(ids), RaceSession.openf1_session_key.is_(None))
            )
        ).all()
        listed = {year: await ctx["openf1"].sessions(year) for year in {y for _, y in rows}}
        for rs, year in rows:
            if match := match_session_key(rs, listed[year]):
                rs.openf1_session_key, ends_at = match
                rs.ends_at = ends_at or rs.ends_at
        await s.commit()
    total = done = 0
    missing: list[IncompleteAnswerError] = []
    for sid in ids:
        if time.monotonic() > ctx["deadline"] - 60:
            break
        try:
            total += await flush_live_session(ctx, sid)
        except IncompleteAnswerError as exc:
            missing.append(exc)
        else:
            done += 1
    note_missing(ctx, missing, done)
    return total


def note_missing(ctx: Ctx, missing: list[IncompleteAnswerError], done: int) -> None:
    """That OpenF1 hasn't got a session is said in the summary and doesn't fail the run. Several and
    none that worked is something else: OpenF1 changed, or our reading of it is wrong."""
    if len(missing) >= 3 and not done:
        raise missing[0]
    ctx.setdefault("notes", []).extend(str(exc) for exc in missing)


async def telemetry_due(ctx: Ctx, now: datetime) -> str | None:
    if ctx.get("store") is None:
        return None
    ids = await sessions_needing_telemetry(ctx["session_factory"], limit=20)
    return f"{len(ids)} session(s) not processed" if ids else None


async def run_telemetry(ctx: Ctx) -> int:
    """One session at a time, stopping when the run's time is nearly up. Each takes some minutes
    at OpenF1's free rate and is saved on its own, so the next run picks up from there. One that
    is cut off is lost work: none is started without time for the longest so far and some more.
    One that can't be processed doesn't stop the rest, but the run still ends as failed, unless
    it is OpenF1 that hasn't got the session."""
    done, longest = 0, 100.0
    failed: list[Exception] = []
    missing: list[IncompleteAnswerError] = []

    async def process(sid: uuid.UUID) -> bool:
        nonlocal done, longest
        start = time.monotonic()
        if start + 1.5 * longest > ctx["deadline"]:
            return False
        try:
            await settings.telemetry_task(ctx, sid)
        except IncompleteAnswerError as exc:
            missing.append(exc)
            return True
        except Exception as exc:
            failed.append(exc)
            # Trouble at OpenF1 or the storage would fail them all, and so would a mistake of ours.
            if _retryable(exc) or len(failed) == 3:
                raise
            return True
        done, longest = done + 1, max(longest, time.monotonic() - start)
        return True

    if "reprocess" in ctx:
        for sid in ctx["reprocess"]:
            if not await process(sid):
                break
    else:
        while ids := await sessions_needing_telemetry(ctx["session_factory"], limit=1):
            if not await process(ids[0]):
                break
    if failed:
        raise failed[0]
    note_missing(ctx, missing, done)
    return done


async def predictions_due(ctx: Ctx, now: datetime) -> str | None:
    """After the Tuesday before a race, and after final practice and qualifying."""
    f: Factory = ctx["session_factory"]
    race_id = await next_race_id(f, now.date())
    if race_id is None:
        return None
    async with f() as s:
        race = await s.get_one(Race, race_id)
        sessions = (
            await s.execute(
                select(RaceSession.type, RaceSession.starts_at).where(
                    RaceSession.race_id == race_id, RaceSession.type.in_(PREDICT_AFTER)
                )
            )
        ).all()
        latest = (
            await s.execute(
                select(func.max(PredictionRun.created_at)).where(PredictionRun.race_id == race_id)
            )
        ).scalar_one()
    sunday = datetime(race.race_date.year, race.race_date.month, race.race_date.day, tzinfo=UTC)
    moments = {"race week": sunday - timedelta(days=5) + timedelta(hours=6)}
    for kind, starts in sessions:
        moments[kind] = starts + timedelta(hours=1) + PREDICT_DELAY
    passed = [(at, name) for name, at in moments.items() if at <= now]
    if not passed:
        return None
    at, name = max(passed)
    return f"{race.name}: {name}" if latest is None or latest < at else None


async def run_predictions(ctx: Ctx) -> int:
    race_id = await next_race_id(ctx["session_factory"], utcnow().date())
    if race_id is not None:
        async with record_run(ctx["session_factory"], "predictions") as run:
            await settings.predictions_task(ctx, race_id)
            run.rows = 1
    return int(race_id is not None)


async def notify_due(ctx: Ctx, _now: datetime) -> str | None:
    on = ctx.get("email_sender") is not None or ctx.get("push_sender") is not None
    return "a channel is configured" if on else None


async def run_notify(ctx: Ctx) -> int:
    f: Factory = ctx["session_factory"]
    # Look back over the time since the last run, so nothing falls between two of them.
    last = await last_success(f, "notifications")
    since = min(utcnow() - last, timedelta(hours=12)) if last else timedelta(hours=1)
    ctx["notify_news_window"] = since + timedelta(minutes=5)
    ctx["notify_starting_lead"] = timedelta(hours=1, minutes=10)
    async with record_run(f, "notifications") as run:
        await settings.notify_tick_task(ctx)
        run.rows = await settings.notify_deliver_task(ctx)
    return run.rows


async def backup_due(ctx: Ctx, now: datetime) -> str | None:
    if ctx.get("store") is None or not ctx.get("backup_enabled"):
        return None
    return await older_than("backup", timedelta(hours=22))(ctx, now)


async def run_backup(ctx: Ctx) -> int:
    async with record_run(ctx["session_factory"], "backup") as run:
        run.rows = int(await settings.backup_task(ctx) is not None)
    return run.rows


async def always(_ctx: Ctx, _now: datetime) -> str | None:
    return "every run"


async def run_statuses(ctx: Ctx) -> int:
    return await tick_sessions(ctx)


async def run_purge(ctx: Ctx) -> int:
    async with record_run(ctx["session_factory"], "account_purge_sweep") as run:
        run.rows = await settings.account_purge_sweep_task(ctx)
    return run.rows


async def only_when_asked(_ctx: Ctx, _now: datetime) -> str | None:
    return None


async def run_season(ctx: Ctx) -> int:
    """A whole season from Jolpica into a database that hasn't got it: the other jobs only follow
    the current year. Rounds that have race results are left alone, so asking again picks up where
    a run stopped, and predictions already made are never replaced."""
    f: Factory = ctx["session_factory"]
    year: int = ctx["season"]
    await ingest_calendar(f, ctx["jolpica"], year)
    await tick_sessions(ctx)
    in_season = select(Season.id).where(Season.year == year).scalar_subquery()
    raced = exists().where(SessionResult.race_id == Race.id, SessionResult.session_type == "R")
    async with f() as s:
        rounds = await s.scalars(
            select(Race.round)
            .where(Race.season_id == in_season, Race.race_date < utcnow().date(), ~raced)
            .order_by(Race.round)
        )
        missing = list(rounds)
    for rnd in missing:  # in order: which team a driver was with is worked out from it
        await ingest_results(f, ctx["jolpica"], year, rnd)
    await ingest_driver_standings(f, ctx["jolpica"], year)
    await ingest_constructor_standings(f, ctx["jolpica"], year)
    await rebuild_ratings(f, year)
    async with f() as s:
        races = await s.scalars(
            select(Race.id)
            .where(
                Race.season_id == in_season,
                raced,
                ~exists().where(PredictionRun.race_id == Race.id),
            )
            .order_by(Race.round)
        )
        unpredicted = list(races)
    for race_id in unpredicted:
        await create_prediction_run(f, race_id)
    return len(missing)


DAILY = timedelta(hours=22)
JOBS: tuple[Job, ...] = (
    Job("backup", 1800, backup_due, run_backup),  # before anything is changed
    Job("calendar", 180, older_than("calendar", DAILY), settings.calendar_task),
    Job("sessions", 60, always, run_statuses),
    Job("entry_list", 180, older_than("entry_list", DAILY), settings.entry_list_task),
    Job("results", 600, results_due, settings.results_task),
    Job("standings", 180, follows_races("standings"), settings.standings_task),
    Job("constructors", 180, follows_races("constructors"), settings.constructors_task),
    Job("weather", 300, weather_due, settings.weather_task),
    Job("predictions", 600, predictions_due, run_predictions),
    Job("fantasy", 300, always, tick_fantasy),
    Job("news", 180, older_than("news", timedelta(minutes=50)), settings.news_task),
    Job("notifications", 300, notify_due, run_notify),
    Job("account_purge", 300, older_than("account_purge_sweep", DAILY), run_purge),
    Job("season", 3600, only_when_asked, run_season),
    Job("laps", 7200, laps_due, run_laps),
    Job(
        "telemetry", 7200, telemetry_due, run_telemetry
    ),  # longest last; the run's own limit ends it
)


def _ago(d: timedelta) -> str:
    hours = d.total_seconds() / 3600
    return f"{hours:.0f} h ago" if hours < 72 else f"{hours / 24:.0f} days ago"


async def take_lease(f: Factory, minutes: float) -> uuid.UUID | None:
    """None when another run holds it. The advisory lock is only held while deciding, so this
    works through a connection pooler; the row is what lasts."""
    async with f() as s, s.begin():
        await s.execute(text("select pg_advisory_xact_lock(hashtext(:k))"), {"k": LEASE})
        cutoff = utcnow() - timedelta(minutes=minutes + 5)
        running = IngestionRun.job == LEASE, IngestionRun.status == "running"
        if (
            await s.execute(
                select(IngestionRun.id).where(*running, IngestionRun.started_at > cutoff)
            )
        ).first():
            return None
        await s.execute(
            update(IngestionRun)
            .where(*running)
            .values(status="failed", finished_at=utcnow(), error="stopped before it finished")
        )
        row = IngestionRun(job=LEASE, status="running")
        s.add(row)
        await s.flush()
        return row.id


async def end_lease(f: Factory, lease: uuid.UUID, outcomes: list[Outcome]) -> None:
    bad = [o.job for o in outcomes if o.status == "failed"]
    async with f() as s, s.begin():
        await s.execute(
            update(IngestionRun)
            .where(IngestionRun.id == lease)
            .values(
                status="failed" if bad else "success",
                finished_at=utcnow(),
                rows=sum(o.status == "ok" for o in outcomes),
                error=f"failed: {', '.join(bad)}" if bad else None,
            )
        )


def _retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code == 429 or exc.response.status_code >= 500
    return isinstance(exc, TRANSIENT) and not isinstance(exc, CircuitOpenError)


async def attempt(
    job: Job, ctx: Ctx, secret: str | None = None, base_delay: float = 10.0
) -> Outcome:
    """Run one job, trying again after passing trouble. Its failure never stops the others."""
    start = time.monotonic()
    for n in range(1, ATTEMPTS + 1):
        left = ctx["deadline"] - time.monotonic()
        if left < 5:
            return Outcome(job.name, "skipped", "no time left; the next run will do it")
        ctx["notes"] = []
        try:
            async with asyncio.timeout(min(job.timeout_s, left)):
                rows = await job.run(ctx)
            detail = "; ".join([f"{rows}", *(f"not available: {n}" for n in ctx["notes"])])
            return Outcome(job.name, "ok", detail, time.monotonic() - start)
        except Exception as exc:
            message = redact(f"{type(exc).__name__}: {exc}", secret).replace("\n", " ")[:200]
            log.warning("job_attempt_failed", job=job.name, attempt=n, error=message)
            if n == ATTEMPTS or not _retryable(exc):
                return Outcome(job.name, "failed", message, time.monotonic() - start)
            pause = base_delay * 2 ** (n - 1) * (0.5 + random.random())  # noqa: S311
            await asyncio.sleep(min(pause, max(0, ctx["deadline"] - time.monotonic() - 5)))
    raise AssertionError("unreachable")


async def run_due(
    ctx: Ctx, only: set[str] | None = None, dry_run: bool = False, now: datetime | None = None
) -> list[Outcome]:
    out: list[Outcome] = []
    for job in JOBS:
        if only is not None and job.name not in only:
            continue
        # Asked one at a time: finishing sessions, say, is what makes their laps due.
        why = "asked for" if only is not None else await job.due(ctx, now or utcnow())
        if why is None:
            continue
        log.info("job_due", job=job.name, reason=why)
        if dry_run:
            out.append(Outcome(job.name, "skipped", f"due: {why}"))
            continue
        out.append(await attempt(job, ctx, ctx.get("db_password")))
    return out


async def sessions_to_reprocess(
    f: Factory, what: str, season: int, rounds: list[int]
) -> list[uuid.UUID]:
    """outdated: ready sessions with files from before heights were kept, or from a past season
    before laps were credited by its own entry list. They stay readable throughout, and asking
    again picks up where a run stopped.
    failed: sessions whose processing gave up.
    missing: those the telemetry job would get to by itself, for having certain rounds first.
    laps: finished sessions without tyre stints, however long ago."""

    def has(suffix: str) -> Any:
        return exists().where(
            TelemetryIndex.race_session_id == RaceSession.id,
            TelemetryIndex.object_key.like(f"%.{suffix}"),
        )

    status = select(TelemetryStatus.status).where(TelemetryStatus.race_session_id == RaceSession.id)
    newest = select(func.max(Season.year)).scalar_subquery()
    if what == "failed":
        wanted: Any = status.scalar_subquery() == "failed"
    elif what == "missing":
        wanted = RaceSession.id.in_(await sessions_needing_telemetry(f, limit=1000))
    elif what == "outdated":
        wanted = (
            (status.scalar_subquery() == "ready")
            & ~has(KEY_SUFFIX)
            & ((Season.year < newest) | ~has("v2.parquet"))
        )
    else:
        wanted = (RaceSession.status == "finished") & ~exists().where(
            Stint.race_session_id == RaceSession.id
        )
    async with f() as s:
        rows = await s.execute(
            select(RaceSession.id)
            .join(Race, Race.id == RaceSession.race_id)
            .join(Season, Season.id == Race.season_id)
            .where(
                Season.year == season,
                Race.round.in_(rounds),
                RaceSession.type.in_(TELEMETRY_TYPES),
                wanted,
            )
            .order_by(RaceSession.starts_at)
        )
        return list(rows.scalars())


async def raced_rounds(f: Factory, season: int, rounds: list[int]) -> list[tuple[int, int]]:
    """For changes that came later than the job looks for them by itself."""
    async with f() as s:
        found = await s.scalars(
            select(Race.round)
            .join(Season, Season.id == Race.season_id)
            .where(Season.year == season, Race.round.in_(rounds), Race.race_date < utcnow().date())
            .order_by(Race.round)
        )
        return [(season, rnd) for rnd in found]


def parse_rounds(raw: str) -> list[int]:
    """ "1-3,7" -> [1, 2, 3, 7]."""
    out: set[int] = set()
    for part in raw.split(","):
        lo, _, hi = part.strip().partition("-")
        out.update(range(int(lo), int(hi or lo) + 1))
    return sorted(out)


async def freshness(f: Factory) -> list[tuple[str, str]]:
    names = ("calendar", "standings", "results", "predictions", "news", "backup")
    now = utcnow()
    return [(n, _ago(now - at) if (at := await last_success(f, n)) else "never") for n in names]


def report(outcomes: list[Outcome], fresh: list[tuple[str, str]]) -> str:
    mark = {"ok": "done", "failed": "**failed**", "skipped": "skipped"}
    lines = ["## Scheduled jobs", ""]
    if outcomes:
        lines += ["| Job | Result | Detail | Seconds |", "| --- | --- | --- | ---: |"]
        lines += [
            f"| {o.job} | {mark[o.status]} | {o.detail.replace('|', '/')} | {o.seconds:.0f} |"
            for o in outcomes
        ]
    else:
        lines.append("Nothing was due.")
    lines += ["", "### Last success", "", "| Data | When |", "| --- | --- |"]
    lines += [f"| {name} | {when} |" for name, when in fresh]
    return "\n".join(lines) + "\n"


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument("--only", default="", help="comma-separated: " + ", ".join(j.name for j in JOBS))
    p.add_argument("--max-minutes", type=float, default=25)
    p.add_argument(
        "--reprocess", choices=("missing", "outdated", "failed", "laps", "results", "season")
    )
    p.add_argument("--season", type=int, default=datetime.now(UTC).year)
    p.add_argument("--rounds", default="1-30")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)
    args.only = {name.strip() for name in args.only.split(",") if name.strip()} or None
    if unknown := (args.only or set()) - {j.name for j in JOBS}:
        p.error(f"unknown jobs: {', '.join(sorted(unknown))}")
    return args


async def main(argv: list[str] | None = None) -> int:
    args = _arguments(argv)
    ctx: Ctx = {"redis": NoQueue()}
    await settings.on_startup(ctx)
    ctx["deadline"] = time.monotonic() + args.max_minutes * 60
    ctx["db_password"] = ctx["engine"].url.password
    f: Factory = ctx["session_factory"]
    lease = None
    outcomes: list[Outcome] = []
    try:
        if not args.dry_run:
            lease = await take_lease(f, args.max_minutes)
            if lease is None:
                print("Another run is still going; leaving it to finish.")
                return 0
        ctx["season"] = args.season
        if args.reprocess == "season":
            args.only = {"season"}
        elif args.reprocess == "results":
            ctx["rounds"] = await raced_rounds(f, args.season, parse_rounds(args.rounds))
            args.only = {"results"}
        elif args.reprocess:
            ctx["reprocess"] = await sessions_to_reprocess(
                f, args.reprocess, args.season, parse_rounds(args.rounds)
            )
            print(f"{len(ctx['reprocess'])} session(s) to reprocess")
            args.only = {"laps" if args.reprocess == "laps" else "telemetry"}
        outcomes = await run_due(ctx, args.only, args.dry_run)
        summary = report(outcomes, await freshness(f))
        print(summary)
        if path := os.environ.get("GITHUB_STEP_SUMMARY"):
            with Path(path).open("a") as out:  # noqa: ASYNC230 - a few lines, nothing else running
                out.write(summary)
        return int(any(o.status == "failed" for o in outcomes))
    finally:
        if lease is not None:
            await end_lease(f, lease, outcomes)
        await settings.on_shutdown(ctx)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
