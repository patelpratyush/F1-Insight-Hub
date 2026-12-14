import base64
import binascii
import uuid
from datetime import datetime

from f1_db.models import Article, ArticleSource, ArticleTag, NewsSource
from sqlalchemy import Exists, exists, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from f1_api.schemas.news import NewsItem, NewsPage, NewsSourceLink, NewsTags


def encode_cursor(published_at: datetime, article_id: uuid.UUID) -> str:
    raw = f"{published_at.isoformat()}|{article_id}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    """Raises ValueError for anything that is not a cursor we issued."""
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
    except (binascii.Error, UnicodeDecodeError) as exc:
        raise ValueError("bad cursor") from exc
    ts, sep, aid = raw.partition("|")
    published_at = datetime.fromisoformat(ts) if sep else None
    if published_at is None or published_at.tzinfo is None:
        raise ValueError("bad cursor")
    return published_at, uuid.UUID(aid)


def _has_tag(kind: str, ref: str) -> Exists:
    return exists().where(
        ArticleTag.article_id == Article.id, ArticleTag.kind == kind, ArticleTag.ref == ref
    )


class NewsService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def page(
        self,
        limit: int,
        before: tuple[datetime, uuid.UUID] | None,
        driver: str | None,
        team: str | None,
    ) -> NewsPage:
        q = select(Article).order_by(Article.published_at.desc(), Article.id.desc())
        if before is not None:
            q = q.where(tuple_(Article.published_at, Article.id) < tuple_(*before))
        if driver:
            q = q.where(_has_tag("driver", driver))
        if team:
            q = q.where(_has_tag("team", team))
        rows = list((await self.session.execute(q.limit(limit + 1))).scalars())
        more = len(rows) > limit
        rows = rows[:limit]
        ids = [a.id for a in rows]
        sources: dict[uuid.UUID, list[NewsSourceLink]] = {i: [] for i in ids}
        for aid, name, url in await self.session.execute(
            select(ArticleSource.article_id, NewsSource.name, ArticleSource.url)
            .join(NewsSource, NewsSource.id == ArticleSource.source_id)
            .where(ArticleSource.article_id.in_(ids))
            .order_by(ArticleSource.published_at, NewsSource.name)
        ):
            sources[aid].append(NewsSourceLink(name=name, url=url))
        tags: dict[uuid.UUID, NewsTags] = {i: NewsTags(drivers=[], teams=[]) for i in ids}
        for tag in (
            await self.session.execute(
                select(ArticleTag).where(ArticleTag.article_id.in_(ids)).order_by(ArticleTag.ref)
            )
        ).scalars():
            t = tags[tag.article_id]
            (t.drivers if tag.kind == "driver" else t.teams).append(tag.ref)
        items = [
            NewsItem(
                id=a.id,
                title=a.title,
                excerpt=a.excerpt,
                image_url=a.image_url,
                published_at=a.published_at,
                sources=sources[a.id],
                tags=tags[a.id],
            )
            for a in rows
        ]
        last = rows[-1] if more and rows else None
        return NewsPage(
            items=items,
            next_cursor=encode_cursor(last.published_at, last.id) if last else None,
        )
