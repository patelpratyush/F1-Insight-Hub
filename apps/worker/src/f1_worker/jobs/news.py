"""News ingestion: fetch each active feed, canonicalise, dedupe, tag and store link-out rows."""

import uuid
from datetime import timedelta
from functools import partial
from urllib.parse import urlsplit

from f1_core.news.aliases import AliasIndex
from f1_core.news.dedupe import is_near_duplicate, simhash64
from f1_core.news.normalize import canonical_url, clean_text
from f1_core.news.tagging import tag_article
from f1_db.base import utcnow
from f1_db.models import Article, ArticleSource, ArticleTag, Driver, NewsSource, Team
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from f1_worker.resilience import CircuitOpenError
from f1_worker.runs import record_run
from f1_worker.sources.rss import FeedError, FeedItems, RawItem, RssClient

DEDUPE_WINDOW = timedelta(hours=48)
MAX_TITLE = 300
# Tracking pixels and feed proxies that are not article images.
IMAGE_HOST_DENYLIST = frozenset(
    {"pixel.wp.com", "stats.wp.com", "feeds.feedburner.com", "www.facebook.com"}
)
_U64 = (1 << 64) - 1


def _signed(h: int) -> int:
    """Postgres BIGINT is signed; store the 64-bit simhash in two's complement."""
    return h - (1 << 64) if h >= 1 << 63 else h


def safe_link(url: str) -> str | None:
    """Canonical https URL with a host, or None (javascript:, data:, hostless, ...)."""
    canon = canonical_url(url)
    parts = urlsplit(canon)
    return canon if parts.scheme == "https" and parts.hostname else None


def safe_image(url: str | None) -> str | None:
    if not url:
        return None
    parts = urlsplit(url.strip())
    if parts.scheme.lower() != "https" or not parts.hostname:
        return None
    return None if parts.hostname in IMAGE_HOST_DENYLIST else url.strip()


async def load_aliases(session_factory: async_sessionmaker[AsyncSession]) -> AliasIndex:
    async with session_factory() as s:
        drivers = (await s.execute(select(Driver))).scalars().all()
        teams = (await s.execute(select(Team))).scalars().all()
        return AliasIndex.build(drivers, teams)


async def _store(
    s: AsyncSession, source_id: uuid.UUID, items: list[RawItem], aliases: AliasIndex
) -> int:
    now = utcnow()
    created = 0
    for item in items:
        link = safe_link(item.link)
        title = clean_text(item.title, MAX_TITLE)
        if link is None or not title:
            continue
        published = min(item.published_at or now, now)
        existing = await s.scalar(select(Article.id).where(Article.canonical_url == link))
        h = simhash64(title)
        if existing is None and h:
            near = await s.execute(
                select(Article.id, Article.simhash).where(
                    Article.published_at.between(
                        published - DEDUPE_WINDOW, published + DEDUPE_WINDOW
                    )
                )
            )
            existing = next((aid for aid, sh in near if is_near_duplicate(sh & _U64, h)), None)
        if existing is not None:  # same story: remember this outlet too
            await s.execute(
                insert(ArticleSource)
                .values(article_id=existing, source_id=source_id, url=link, published_at=published)
                .on_conflict_do_nothing()
            )
            continue
        excerpt = clean_text(item.summary)
        article = Article(
            canonical_url=link,
            title=title,
            excerpt=excerpt,
            image_url=safe_image(item.image_url),
            published_at=published,
            simhash=_signed(h),
            first_source_id=source_id,
        )
        s.add(article)
        await s.flush()
        s.add(
            ArticleSource(
                article_id=article.id, source_id=source_id, url=link, published_at=published
            )
        )
        tags = tag_article(title, excerpt, aliases)
        s.add_all(ArticleTag(article_id=article.id, kind="driver", ref=r) for r in tags.drivers)
        s.add_all(ArticleTag(article_id=article.id, kind="team", ref=r) for r in tags.teams)
        await s.flush()
        created += 1
    return created


async def ingest_news(
    session_factory: async_sessionmaker[AsyncSession], client: RssClient, aliases: AliasIndex
) -> int:
    """Returns the number of new articles. A failing source only records its status."""
    async with record_run(session_factory, "news") as run:
        async with session_factory() as s:
            sources = (
                (
                    await s.execute(
                        select(NewsSource).where(NewsSource.active).order_by(NewsSource.key)
                    )
                )
                .scalars()
                .all()
            )
        for src in sources:
            items: list[RawItem] = []
            try:
                items = await client.breaker(src.key).call(partial(client.fetch, src))
                kind = "malformed" if isinstance(items, FeedItems) and items.malformed else "ok"
                status = f"{kind}: {len(items)} items"
            except CircuitOpenError:
                status = "error: circuit open"
            except FeedError as exc:
                status = f"error: {exc}"
            except Exception as exc:  # network errors etc.: never block the other sources
                status = f"error: {type(exc).__name__}: {exc}"[:500]
            async with session_factory() as s:
                run.rows += await _store(s, src.id, items, aliases)
                await s.execute(
                    update(NewsSource)
                    .where(NewsSource.id == src.id)
                    .values(last_fetched_at=utcnow(), last_status=status)
                )
                await s.commit()
        return run.rows
