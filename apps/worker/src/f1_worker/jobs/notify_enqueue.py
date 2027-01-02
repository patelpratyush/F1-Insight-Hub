"""Domain triggers -> notification_outbox rows (idempotent on user, event, channel)."""

import math
from datetime import datetime, timedelta
from typing import Any

import structlog
from f1_core.notifications.events import CHANNELS, Audience, NotificationEvent, event_id
from f1_core.notifications.preferences import should_send
from f1_db.base import utcnow
from f1_db.models import (
    Article,
    ArticleTag,
    Driver,
    FantasyScore,
    FantasyTeam,
    Favorite,
    NotificationOutbox,
    NotificationPrefs,
    PredictionRun,
    Race,
    RaceSession,
    ScoringRule,
    Season,
    SessionResult,
)
from sqlalchemy import exists, func, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import aliased

from f1_worker.jobs.notify_deliver import prefs_of

STARTING_LEAD = timedelta(minutes=15)
RESULTS_WINDOW = timedelta(days=2)
NEWS_WINDOW = timedelta(minutes=10)
LOCK_LEAD = timedelta(hours=24)  # long enough for late or missed runs
PREDICTION_WINDOW = timedelta(days=2)
SESSION_NAMES = {
    "FP1": "Practice 1",
    "FP2": "Practice 2",
    "FP3": "Practice 3",
    "SQ": "Sprint Qualifying",
    "SPRINT": "Sprint",
    "Q": "Qualifying",
    "R": "Race",
}

log = structlog.get_logger()


async def enqueue_event(
    session_factory: async_sessionmaker[AsyncSession],
    event: NotificationEvent,
    now: datetime | None = None,
) -> int:
    """Rows inserted. Users without the topic enabled never get rows; quiet hours defer."""
    now = now or utcnow()
    aud = event.audience
    q = select(NotificationPrefs).where(NotificationPrefs.topics[event.type].as_boolean().is_(True))
    if aud.user_ids:
        q = q.where(NotificationPrefs.user_id.in_(aud.user_ids))
    elif aud.favorites:
        q = q.where(
            exists().where(
                Favorite.user_id == NotificationPrefs.user_id,
                tuple_(Favorite.kind, Favorite.ref).in_(aud.favorites),
            )
        )
    inserted = 0
    async with session_factory() as s:
        for row in (await s.execute(q)).scalars().all():
            prefs = prefs_of(row)
            for channel in CHANNELS:
                decision = should_send(prefs, event, channel, now)
                if not decision.send and decision.defer_until is None:
                    continue
                result = await s.execute(
                    insert(NotificationOutbox)
                    .values(
                        user_id=row.user_id,
                        event_id=event.id,
                        channel=channel,
                        payload_json={"type": event.type, "data": dict(event.data)},
                        next_attempt_at=decision.defer_until or now,
                    )
                    .on_conflict_do_nothing(index_elements=["user_id", "event_id", "channel"])
                )
                inserted += result.rowcount or 0  # type: ignore[attr-defined]
        await s.commit()
    return inserted


async def _session_starting(
    s: AsyncSession, now: datetime, lead: timedelta = STARTING_LEAD
) -> list[NotificationEvent]:
    rows = await s.execute(
        select(RaceSession.type, RaceSession.starts_at, Race.name, Race.round, Season.year)
        .join(Race, Race.id == RaceSession.race_id)
        .join(Season, Season.id == Race.season_id)
        .where(
            RaceSession.status == "scheduled",
            RaceSession.starts_at > now,
            RaceSession.starts_at <= now + lead,
        )
    )
    return [
        NotificationEvent(
            id=event_id("session_starting", year, rnd, stype),
            type="session_starting",
            audience=Audience(),
            data={
                "race_name": name,
                "session_name": SESSION_NAMES.get(stype, stype),
                "season": year,
                "round": rnd,
                "minutes": math.ceil((starts_at - now).total_seconds() / 60),
                "expires_at": starts_at.isoformat(),
            },
        )
        for stype, starts_at, name, rnd, year in rows
    ]


async def _race_results(s: AsyncSession, now: datetime) -> list[NotificationEvent]:
    rows = await s.execute(
        select(Race.name, Race.round, Season.year)
        .join(Season, Season.id == Race.season_id)
        .join(RaceSession, (RaceSession.race_id == Race.id) & (RaceSession.type == "R"))
        .where(
            RaceSession.status == "finished",
            RaceSession.starts_at >= now - RESULTS_WINDOW,
            exists().where(SessionResult.race_id == Race.id, SessionResult.session_type == "R"),
        )
    )
    return [
        NotificationEvent(
            id=event_id("race_results", year, rnd),
            type="race_results",
            audience=Audience(),
            data={"race_name": name, "season": year, "round": rnd},
        )
        for name, rnd, year in rows
    ]


async def _favorite_driver_news(
    s: AsyncSession, now: datetime, window: timedelta = NEWS_WINDOW
) -> list[NotificationEvent]:
    rows = await s.execute(
        select(Article.id, Article.title, ArticleTag.ref, Driver.given_name, Driver.family_name)
        .join(ArticleTag, (ArticleTag.article_id == Article.id) & (ArticleTag.kind == "driver"))
        .outerjoin(Driver, Driver.ref == ArticleTag.ref)
        .where(Article.created_at >= now - window)
        .order_by(Article.id, ArticleTag.ref)
    )
    by_article: dict[Any, tuple[str, list[tuple[str, str]]]] = {}
    for aid, title, ref, given, family in rows:
        name = f"{given} {family}" if family else ref
        by_article.setdefault(aid, (title, []))[1].append((ref, name))
    # One notification per article, to fans of any driver it mentions.
    return [
        NotificationEvent(
            id=event_id("favorite_driver_news", aid),
            type="favorite_driver_news",
            audience=Audience(favorites=tuple(("driver", ref) for ref, _ in drivers)),
            data={
                "title": title,
                "driver_ref": drivers[0][0],
                "driver_name": ", ".join(name for _, name in drivers),
            },
        )
        for aid, (title, drivers) in by_article.items()
    ]


async def _fantasy_locks(s: AsyncSession, now: datetime) -> list[NotificationEvent]:
    """Teams lock when qualifying starts, as in the api's fantasy_teams service."""
    q, r = aliased(RaceSession), aliased(RaceSession)
    locks_at = func.coalesce(q.starts_at, r.starts_at)
    rows = (
        await s.execute(
            select(locks_at, Race.name, Race.round, Season.year, Season.id)
            .join(Season, Season.id == Race.season_id)
            .join(r, (r.race_id == Race.id) & (r.type == "R"))
            .outerjoin(q, (q.race_id == Race.id) & (q.type == "Q"))
            .where(locks_at > now, locks_at <= now + LOCK_LEAD, r.status != "cancelled")
        )
    ).all()
    events = []
    for at, name, rnd, year, season_id in rows:
        owners = (
            await s.execute(select(FantasyTeam.user_id).where(FantasyTeam.season_id == season_id))
        ).scalars()
        if users := tuple(owners):  # an empty audience would mean everybody
            events.append(
                NotificationEvent(
                    id=event_id("fantasy_lock_reminder", year, rnd),
                    type="fantasy_lock_reminder",
                    audience=Audience(user_ids=users),
                    data={"race_name": name, "expires_at": at.isoformat()},
                )
            )
    return events


async def _fantasy_scores(s: AsyncSession, now: datetime) -> list[NotificationEvent]:
    """One event per team owner who wants them: everybody has their own points."""
    wanted = NotificationPrefs.topics["fantasy_scored"].as_boolean().is_(True)
    rows = await s.execute(
        select(FantasyTeam.user_id, FantasyScore.total, Race.name, Race.round, Season.year)
        .join(FantasyTeam, FantasyTeam.id == FantasyScore.team_id)
        .join(ScoringRule, ScoringRule.version == FantasyScore.rules_version)
        .join(NotificationPrefs, NotificationPrefs.user_id == FantasyTeam.user_id)
        .join(Race, Race.id == FantasyScore.race_id)
        .join(Season, Season.id == Race.season_id)
        .join(RaceSession, (RaceSession.race_id == Race.id) & (RaceSession.type == "R"))
        .where(ScoringRule.active, wanted, RaceSession.starts_at >= now - RESULTS_WINDOW)
    )
    return [
        NotificationEvent(
            id=event_id("fantasy_scored", year, rnd),
            type="fantasy_scored",
            audience=Audience(user_ids=(user_id,)),
            data={"race_name": name, "points": total},
        )
        for user_id, total, name, rnd, year in rows
    ]


async def _predictions(s: AsyncSession, now: datetime) -> list[NotificationEvent]:
    """The first prediction for a race to come. Later ones, after each session, say nothing."""
    rows = await s.execute(
        select(Race.name, Race.round, Season.year)
        .join(Season, Season.id == Race.season_id)
        .where(
            Race.race_date >= now.date(),
            exists().where(
                PredictionRun.race_id == Race.id,
                PredictionRun.created_at >= now - PREDICTION_WINDOW,
            ),
        )
    )
    return [
        NotificationEvent(
            id=event_id("prediction_published", year, rnd),
            type="prediction_published",
            audience=Audience(),
            data={"race_name": name, "season": year, "round": rnd},
        )
        for name, rnd, year in rows
    ]


async def tick_notifications(ctx: dict[str, Any], now: datetime | None = None) -> int:
    """Detects trigger events and enqueues them; delivery starts right away. Runs every minute in
    the always-on worker and with each scheduled run otherwise."""
    now = now or utcnow()
    session_factory: async_sessionmaker[AsyncSession] = ctx["session_factory"]
    async with session_factory() as s:
        events = [
            *await _session_starting(s, now, ctx.get("notify_starting_lead", STARTING_LEAD)),
            *await _race_results(s, now),
            *await _favorite_driver_news(s, now, ctx.get("notify_news_window", NEWS_WINDOW)),
            *await _fantasy_locks(s, now),
            *await _fantasy_scores(s, now),
            *await _predictions(s, now),
        ]
    total = 0
    for event in events:
        total += await enqueue_event(session_factory, event, now)
    if total:
        await ctx["redis"].enqueue_job("notify_deliver_task")
    return total
