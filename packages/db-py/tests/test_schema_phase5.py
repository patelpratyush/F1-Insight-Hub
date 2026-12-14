import pytest
from f1_db.models import NewsSource, NotificationOutbox, NotificationPrefs, PushSubscription
from f1_db.session import make_session_factory
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine


async def test_news_tables_exist(engine: AsyncEngine) -> None:
    async with engine.connect() as conn:
        names = await conn.run_sync(lambda c: set(inspect(c).get_table_names()))
    assert names >= {"news_sources", "articles", "article_sources", "article_tags"}


async def test_news_sources_are_seeded_https_with_matching_host(engine: AsyncEngine) -> None:
    async with make_session_factory(engine)() as s:
        sources = (await s.execute(select(NewsSource))).scalars().all()
    assert {src.key for src in sources} >= {"bbc", "autosport", "motorsport", "racefans"}
    for src in sources:
        assert src.feed_url.startswith(f"https://{src.host}/")
        assert src.active


async def test_outbox_unique_per_user_event_channel(engine: AsyncEngine) -> None:
    factory = make_session_factory(engine)
    row = {"user_id": "u-outbox", "event_id": "race_results:2097:1", "payload_json": {}}
    async with factory() as s:
        s.add(NotificationOutbox(channel="email", **row))
        s.add(NotificationOutbox(channel="push", **row))
        await s.commit()
        s.add(NotificationOutbox(channel="email", **row))
        with pytest.raises(IntegrityError):
            await s.commit()


async def test_prefs_default_off_and_push_endpoint_unique(engine: AsyncEngine) -> None:
    factory = make_session_factory(engine)
    sub = {"endpoint": "https://push.example/1", "p256dh": "k", "auth": "a"}
    async with factory() as s:
        s.add(NotificationPrefs(user_id="u-prefs"))
        s.add(PushSubscription(user_id="u-prefs", **sub))
        await s.commit()
        prefs = await s.get(NotificationPrefs, "u-prefs")
        assert prefs is not None
        assert (prefs.email_enabled, prefs.push_enabled, prefs.topics) == (False, False, {})
        assert prefs.timezone == "UTC" and prefs.quiet_start is None
        s.add(PushSubscription(user_id="other", **sub))
        with pytest.raises(IntegrityError):
            await s.commit()
