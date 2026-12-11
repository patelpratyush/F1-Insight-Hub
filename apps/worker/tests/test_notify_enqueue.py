from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
from f1_core.notifications.events import Audience, NotificationEvent, event_id
from f1_db.models import (
    Article,
    ArticleTag,
    Driver,
    Favorite,
    NewsSource,
    NotificationOutbox,
    NotificationPrefs,
    Race,
    RaceSession,
    Season,
    SessionResult,
    Team,
)
from f1_worker.jobs.notify_enqueue import enqueue_event, tick_notifications
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

NOW = datetime(2025, 6, 1, 12, 0, tzinfo=UTC)
ALL_TOPICS = {
    "race_results": True,
    "session_starting": True,
    "favorite_driver_news": True,
}


@pytest.fixture
async def sf(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    async with session_factory() as s:
        await s.execute(
            text(
                "truncate notification_outbox, notification_prefs, push_subscriptions, favorites,"
                " article_tags, article_sources, articles, news_sources"
            )
        )
        await s.commit()
    yield session_factory


async def add_prefs(sf: async_sessionmaker[AsyncSession], user_id: str, **over: Any) -> None:
    values: dict[str, Any] = {
        "email_enabled": True,
        "push_enabled": True,
        "topics": ALL_TOPICS,
        **over,
    }
    async with sf() as s:
        s.add(NotificationPrefs(user_id=user_id, **values))
        await s.commit()


async def outbox(sf: async_sessionmaker[AsyncSession]) -> list[NotificationOutbox]:
    async with sf() as s:
        q = select(NotificationOutbox).order_by(
            NotificationOutbox.user_id, NotificationOutbox.channel
        )
        return list((await s.execute(q)).scalars())


def results_event() -> NotificationEvent:
    return NotificationEvent(
        id=event_id("race_results", 2025, 8),
        type="race_results",
        audience=Audience(),
        data={"race_name": "Monaco GP", "season": 2025, "round": 8},
    )


async def test_enqueue_same_event_twice_creates_one_row_per_user_channel(
    sf: async_sessionmaker[AsyncSession],
) -> None:
    await add_prefs(sf, "u1")
    await add_prefs(sf, "u2", email_enabled=False)
    await add_prefs(sf, "u3", topics={"race_results": False})
    assert await enqueue_event(sf, results_event(), now=NOW) == 3
    assert await enqueue_event(sf, results_event(), now=NOW) == 0
    rows = await outbox(sf)
    assert [(r.user_id, r.channel) for r in rows] == [
        ("u1", "email"),
        ("u1", "push"),
        ("u2", "push"),
    ]
    assert rows[0].payload_json == {
        "type": "race_results",
        "data": {"race_name": "Monaco GP", "season": 2025, "round": 8},
    }
    assert all(r.status == "pending" and r.next_attempt_at == NOW for r in rows)


async def test_quiet_hours_defer_instead_of_drop(sf: async_sessionmaker[AsyncSession]) -> None:
    await add_prefs(sf, "u1", quiet_start=time(11, 0), quiet_end=time(13, 30))
    assert await enqueue_event(sf, results_event(), now=NOW) == 2
    rows = await outbox(sf)
    assert {r.next_attempt_at for r in rows} == {datetime(2025, 6, 1, 13, 30, tzinfo=UTC)}


async def test_favorites_audience_and_explicit_users(sf: async_sessionmaker[AsyncSession]) -> None:
    for u in ("fan", "other", "target"):
        await add_prefs(sf, u, push_enabled=False)
    async with sf() as s:
        s.add(Favorite(user_id="fan", kind="driver", ref="norris"))
        s.add(Favorite(user_id="other", kind="driver", ref="leclerc"))
        await s.commit()
    news = NotificationEvent(
        id=event_id("favorite_driver_news", "a1"),
        type="favorite_driver_news",
        audience=Audience(favorites=(("driver", "norris"), ("driver", "piastri"))),
        data={},
    )
    assert await enqueue_event(sf, news, now=NOW) == 1
    targeted = NotificationEvent(
        id=event_id("race_results", "x"),
        type="race_results",
        audience=Audience(user_ids=("target",)),
        data={},
    )
    assert await enqueue_event(sf, targeted, now=NOW) == 1
    assert [(r.user_id, r.event_id) for r in await outbox(sf)] == [
        ("fan", "favorite_driver_news:a1"),
        ("target", "race_results:x"),
    ]


@pytest.fixture
async def calendar(session_factory: async_sessionmaker[AsyncSession]) -> None:
    async with session_factory() as s:
        await s.execute(text("truncate seasons, drivers, teams cascade"))
        season = Season(year=2025)
        d = Driver(ref="norris", given_name="Lando", family_name="Norris", code="NOR")
        t = Team(ref="mclaren", name="McLaren")
        s.add_all([season, d, t])
        await s.flush()
        race = Race(
            season_id=season.id,
            round=8,
            name="Monaco GP",
            circuit_name="Monaco",
            race_date=date(2025, 6, 1),
        )
        old = Race(
            season_id=season.id,
            round=7,
            name="Old GP",
            circuit_name="Old",
            race_date=date(2025, 5, 1),
        )
        s.add_all([race, old])
        await s.flush()
        s.add_all(
            [
                RaceSession(race_id=race.id, type="Q", starts_at=NOW + timedelta(minutes=14)),
                RaceSession(race_id=race.id, type="FP3", starts_at=NOW + timedelta(minutes=50)),
                RaceSession(
                    race_id=race.id,
                    type="R",
                    starts_at=NOW - timedelta(hours=3),
                    status="finished",
                ),
                RaceSession(
                    race_id=old.id,
                    type="R",
                    starts_at=NOW - timedelta(days=31),
                    status="finished",
                ),
            ]
        )
        for r in (race, old):
            s.add(
                SessionResult(
                    race_id=r.id,
                    session_type="R",
                    driver_id=d.id,
                    team_id=t.id,
                    position=1,
                    points=25,
                    status="Finished",
                )
            )
        await s.commit()


class FakeArq:
    def __init__(self) -> None:
        self.jobs: list[tuple[Any, ...]] = []

    async def enqueue_job(self, *args: Any, **kwargs: Any) -> None:
        self.jobs.append(args)


async def test_tick_triggers_session_results_and_news(
    sf: async_sessionmaker[AsyncSession], calendar: None
) -> None:
    await add_prefs(sf, "u1", push_enabled=False)
    async with sf() as s:
        s.add(Favorite(user_id="u1", kind="driver", ref="norris"))
        src = NewsSource(key="t", name="T", feed_url="https://t.test/f", host="t.test")
        s.add(src)
        await s.flush()
        for i, age in enumerate((timedelta(minutes=3), timedelta(minutes=30))):
            art = Article(
                canonical_url=f"https://t.test/{i}",
                title=f"Norris story {i}",
                excerpt="",
                published_at=NOW - age,
                simhash=0,
                first_source_id=src.id,
                created_at=NOW - age,
            )
            s.add(art)
            await s.flush()
            s.add(ArticleTag(article_id=art.id, kind="driver", ref="norris"))
        await s.commit()
    arq = FakeArq()
    ctx: dict[str, Any] = {"session_factory": sf, "redis": arq}
    assert await tick_notifications(ctx, now=NOW) == 3
    ids = sorted(r.event_id for r in await outbox(sf))
    assert ids[0].startswith("favorite_driver_news:")
    assert ids[1:] == ["race_results:2025:8", "session_starting:2025:8:Q"]
    assert arq.jobs == [("notify_deliver_task",)]  # deliver right away, not on the next minute
    assert await tick_notifications(ctx, now=NOW + timedelta(seconds=30)) == 0
    assert len(arq.jobs) == 1
    rows = {r.event_id: r for r in await outbox(sf)}
    start = rows["session_starting:2025:8:Q"].payload_json["data"]
    assert start == {
        "race_name": "Monaco GP",
        "session_name": "Qualifying",
        "season": 2025,
        "round": 8,
        "minutes": 14,
    }
    news = next(r for k, r in rows.items() if k.startswith("favorite_driver_news"))
    assert news.payload_json["data"]["driver_name"] == "Lando Norris"
    assert news.payload_json["data"]["title"] == "Norris story 0"
