from f1_db.models import NewsSource
from f1_db.session import make_session_factory
from sqlalchemy import inspect, select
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
