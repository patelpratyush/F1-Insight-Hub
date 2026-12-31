import asyncio
import uuid
from datetime import UTC, datetime
from typing import Any, ClassVar

import structlog
from arq import cron, func
from arq.connections import RedisSettings
from arq.cron import CronJob
from f1_db.session import make_engine, make_session_factory
from f1_db.storage import ObjectStore
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from f1_worker.delivery.email_resend import ResendEmailSender
from f1_worker.delivery.webpush import WebPushSender
from f1_worker.jobs.account_purge import account_purge, purge_overdue
from f1_worker.jobs.backup import run_backup
from f1_worker.jobs.calendar import ingest_calendar
from f1_worker.jobs.constructors import ingest_constructor_standings
from f1_worker.jobs.entry_list import ingest_entry_list
from f1_worker.jobs.fantasy_scoring import score_race, tick_fantasy
from f1_worker.jobs.live_flush import flush_live_session
from f1_worker.jobs.live_poll import poll_live_session
from f1_worker.jobs.news import ingest_news, load_aliases
from f1_worker.jobs.notify_deliver import deliver_pending
from f1_worker.jobs.notify_enqueue import tick_notifications
from f1_worker.jobs.predictions import next_race_id, predict_race
from f1_worker.jobs.results import ingest_results
from f1_worker.jobs.standings import ingest_driver_standings
from f1_worker.jobs.telemetry import process_session_telemetry, sessions_needing_telemetry
from f1_worker.jobs.weather import ingest_weather
from f1_worker.scheduling import (
    races_needing_weather,
    rounds_needing_results,
    rounds_to_recheck,
    tick_sessions,
)
from f1_worker.sources.jolpica import JolpicaClient
from f1_worker.sources.openf1 import OpenF1Client
from f1_worker.sources.openf1_telemetry import OpenF1TelemetryLoader
from f1_worker.sources.openf1_turns import Turns
from f1_worker.sources.openmeteo import OpenMeteoClient
from f1_worker.sources.rss import RssClient

log = structlog.get_logger()


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "postgresql+asyncpg://f1:f1@localhost:5432/f1"
    redis_url: str = "redis://localhost:6379/0"

    environment: str = "development"
    sentry_dsn: str = ""
    # OpenF1 free tier allows 30 requests/min; one poll hits 7 endpoints.
    openf1_poll_seconds: float = 15.0
    # Telemetry object storage (S3-compatible). Empty bucket = telemetry disabled (cost-free).
    s3_endpoint: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket: str = ""
    # Notifications. Each channel is off unless configured (cost-free default).
    email_provider: str = ""  # "resend" enables email
    resend_api_key: str = ""
    email_from: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = ""  # mailto: or https: contact for push services
    push_extra_hosts: list[str] = []  # exact hosts allowed besides the push services (e2e)
    unsubscribe_secret: str = ""
    web_base_url: str = "http://localhost:3000"
    api_base_url: str = "http://localhost:8000"
    # Phase 3/4 triggers; their tables are not on this branch yet.
    notify_fantasy_enabled: bool = False
    notify_predictions_enabled: bool = False
    # Daily pg_dump to object storage; also needs the S3 settings above (cost-free default: off).
    backup_enabled: bool = False

    @field_validator("redis_url")
    @classmethod
    def _off_is_empty(cls, value: str) -> str:
        return "" if value.strip().lower() == "off" else value  # as on the api


async def standings_task(ctx: dict[str, Any]) -> int:
    year = datetime.now(UTC).year
    return await ingest_driver_standings(ctx["session_factory"], ctx["jolpica"], year)


async def calendar_task(ctx: dict[str, Any]) -> int:
    return await ingest_calendar(ctx["session_factory"], ctx["jolpica"], datetime.now(UTC).year)


async def constructors_task(ctx: dict[str, Any]) -> int:
    year = datetime.now(UTC).year
    return await ingest_constructor_standings(ctx["session_factory"], ctx["jolpica"], year)


async def entry_list_task(ctx: dict[str, Any]) -> int:
    return await ingest_entry_list(ctx["session_factory"], ctx["jolpica"], datetime.now(UTC).year)


async def results_task(ctx: dict[str, Any]) -> int:
    year = datetime.now(UTC).year
    total = 0
    rounds = set(ctx.get("rounds", []))  # asked for by hand
    if "rounds" not in ctx:
        rounds |= {(year, r) for r in await rounds_needing_results(ctx["session_factory"], year)}
        rounds.update(await rounds_to_recheck(ctx["session_factory"], datetime.now(UTC)))
    for y, rnd in sorted(rounds):
        total += await ingest_results(ctx["session_factory"], ctx["jolpica"], y, rnd)
    return total


async def weather_task(ctx: dict[str, Any]) -> int:
    total = 0
    for race_id in await races_needing_weather(ctx["session_factory"], datetime.now(UTC).date()):
        total += await ingest_weather(ctx["session_factory"], ctx["openmeteo"], race_id)
    return total


async def telemetry_task(ctx: dict[str, Any], race_session_id: uuid.UUID) -> int:
    if ctx.get("store") is None:
        log.info("telemetry_disabled", reason="no object storage configured")
        return 0
    return await process_session_telemetry(
        ctx["session_factory"], ctx["store"], ctx["telemetry_loader"], race_session_id
    )


async def rescore_task(ctx: dict[str, Any], race_id: str, rules_version: int) -> int:
    """Admin rescore (enqueued by the api): writes rows for `rules_version`, keeps old ones."""
    return await score_race(ctx["session_factory"], uuid.UUID(race_id), rules_version)


async def telemetry_backfill_task(ctx: dict[str, Any]) -> int:
    if ctx.get("store") is None:
        return 0
    ids = await sessions_needing_telemetry(ctx["session_factory"], limit=3)
    for sid in ids:
        await ctx["redis"].enqueue_job("telemetry_task", sid)
    return len(ids)


async def predictions_task(ctx: dict[str, Any], race_id: uuid.UUID) -> str:
    return str(await predict_race(ctx["session_factory"], ctx["jolpica"], race_id))


async def predictions_weekly_task(ctx: dict[str, Any]) -> int:
    """Tuesday after a race: first prediction for the next race (predicted grid)."""
    race_id = await next_race_id(ctx["session_factory"], datetime.now(UTC).date())
    if race_id is None:
        return 0
    await ctx["redis"].enqueue_job("predictions_task", race_id, _job_id=f"predict:{race_id}:tue")
    return 1


async def news_task(ctx: dict[str, Any]) -> int:
    aliases = await load_aliases(ctx["session_factory"])
    return await ingest_news(ctx["session_factory"], ctx["rss"], aliases)


async def notify_tick_task(ctx: dict[str, Any]) -> int:
    return await tick_notifications(ctx)


async def notify_deliver_task(ctx: dict[str, Any]) -> int:
    stats = await deliver_pending(ctx["session_factory"], ctx["email_sender"], ctx["push_sender"])
    return stats.sent


async def backup_task(ctx: dict[str, Any]) -> str | None:
    if ctx.get("store") is None or not ctx.get("backup_enabled"):
        log.info("backup_disabled", reason="needs BACKUP_ENABLED=true and object storage")
        return None
    result = await asyncio.to_thread(
        run_backup, ctx["store"], ctx["database_url"], datetime.now(UTC)
    )
    log.info(
        "backup_uploaded",
        key=result.key,
        size_bytes=result.size_bytes,
        duration_s=result.duration_s,
        deleted=len(result.deleted),
    )
    return result.key


async def account_purge_task(ctx: dict[str, Any], user_id: str) -> bool:
    """Enqueued by DELETE /v1/account; idempotent."""
    return (await account_purge(ctx["session_factory"], user_id)).purged


async def account_purge_sweep_task(ctx: dict[str, Any]) -> int:
    return await purge_overdue(ctx["session_factory"])


async def on_startup(ctx: dict[str, Any]) -> None:
    cfg = Config()
    if cfg.sentry_dsn:
        import sentry_sdk

        sentry_sdk.init(
            dsn=cfg.sentry_dsn,
            environment=cfg.environment,
            traces_sample_rate=0.1,
            send_default_pii=False,
        )
    ctx["engine"] = make_engine(cfg.database_url, pool_size=5, max_overflow=5)
    ctx["session_factory"] = make_session_factory(ctx["engine"])
    ctx["jolpica"] = JolpicaClient()
    turns = Turns()  # one queue, as the limits are for all requests together
    ctx["openf1"] = OpenF1Client(turns=turns)
    ctx["openmeteo"] = OpenMeteoClient()
    ctx["telemetry_loader"] = OpenF1TelemetryLoader(turns=turns)
    ctx["rss"] = RssClient()
    ctx["email_sender"] = (
        ResendEmailSender(
            cfg.resend_api_key,
            cfg.email_from,
            cfg.unsubscribe_secret,
            cfg.web_base_url,
            cfg.api_base_url,
        )
        if cfg.email_provider == "resend"
        and cfg.resend_api_key
        and cfg.email_from
        and cfg.unsubscribe_secret
        else None
    )
    ctx["push_sender"] = (
        WebPushSender(cfg.vapid_private_key, cfg.vapid_subject, tuple(cfg.push_extra_hosts))
        if cfg.vapid_private_key and cfg.vapid_subject
        else None
    )
    ctx["notify_fantasy_enabled"] = cfg.notify_fantasy_enabled
    ctx["notify_predictions_enabled"] = cfg.notify_predictions_enabled
    ctx["backup_enabled"] = cfg.backup_enabled
    ctx["database_url"] = cfg.database_url
    ctx["store"] = (
        ObjectStore(cfg.s3_endpoint or None, cfg.s3_access_key, cfg.s3_secret_key, cfg.s3_bucket)
        if cfg.s3_bucket
        else None
    )
    ctx["openf1_poll_seconds"] = cfg.openf1_poll_seconds


async def on_shutdown(ctx: dict[str, Any]) -> None:
    await ctx["jolpica"].client.aclose()
    await ctx["openf1"].client.aclose()
    await ctx["openmeteo"].client.aclose()
    await ctx["telemetry_loader"].client.aclose()
    await ctx["rss"].client.aclose()
    if ctx["email_sender"] is not None:
        await ctx["email_sender"].client.aclose()
    await ctx["engine"].dispose()


class WorkerSettings:
    functions: ClassVar[list[Any]] = [
        standings_task,
        # A live poll runs for the whole session (default 120 s timeout would kill it); no kept
        # result, so tick_sessions can re-enqueue the fixed job id after a crash.
        func(poll_live_session, timeout=4 * 3600, max_tries=1, keep_result=0),
        flush_live_session,
        # ~44 paced OpenF1 requests per session (free tier): a few minutes.
        func(telemetry_task, timeout=1800, max_tries=2),
        func(predictions_task, timeout=600),
        rescore_task,
        notify_deliver_task,
        func(backup_task, timeout=2 * 3600, max_tries=1),
        account_purge_task,
    ]
    cron_jobs: ClassVar[list[CronJob]] = [
        cron(standings_task, minute={0, 30}, unique=True, run_at_startup=True),
        cron(tick_sessions, unique=True),  # every minute
        cron(calendar_task, hour={3}, minute={0}, unique=True, run_at_startup=True),
        cron(constructors_task, minute={10}, unique=True),
        cron(entry_list_task, hour={3}, minute={5}, unique=True),  # after the calendar
        cron(results_task, minute={20}, unique=True),
        cron(telemetry_backfill_task, hour={4}, minute={30}, unique=True),
        cron(weather_task, hour={0, 3, 6, 9, 12, 15, 18, 21}, minute={40}, unique=True),
        cron(predictions_weekly_task, weekday={1}, hour={6}, minute={0}, unique=True),  # Tuesday
        cron(tick_fantasy, minute=set(range(0, 60, 5)), unique=True),
        cron(news_task, minute=set(range(0, 60, 10)), unique=True),
        cron(notify_tick_task, unique=True),  # every minute; enqueues delivery itself
        cron(notify_deliver_task, unique=True),  # sweeper for retries and deferred rows
        cron(backup_task, hour={2}, minute={15}, unique=True, timeout=2 * 3600, max_tries=1),
        cron(account_purge_sweep_task, hour={5}, minute={15}, unique=True),  # daily safety net
    ]
    on_startup = on_startup
    on_shutdown = on_shutdown
    redis_settings = RedisSettings.from_dsn(Config().redis_url or "redis://localhost:6379/0")
    max_tries = 3
    job_timeout = 120
