import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from f1_db.base import Base, IdMixin, utcnow


class NewsSource(IdMixin, Base):
    __tablename__ = "news_sources"
    key: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    feed_url: Mapped[str]
    host: Mapped[str]  # allowlist: the feed and its redirects must stay on this host
    active: Mapped[bool] = mapped_column(default=True)
    last_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_status: Mapped[str | None]


class Article(IdMixin, Base):
    """Only link-out metadata is stored: no full text (feed terms)."""

    __tablename__ = "articles"
    __table_args__ = (Index("ix_articles_published_at_id", "published_at", "id"),)
    canonical_url: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str]
    excerpt: Mapped[str]  # plain text, <= 280 chars
    image_url: Mapped[str | None]
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    simhash: Mapped[int] = mapped_column(BigInteger)  # signed view of the 64-bit simhash
    first_source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("news_sources.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ArticleSource(Base):
    __tablename__ = "article_sources"
    article_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True
    )
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("news_sources.id"), primary_key=True)
    url: Mapped[str]
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ArticleTag(Base):
    __tablename__ = "article_tags"
    __table_args__ = (Index("ix_article_tags_kind_ref", "kind", "ref"),)
    article_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[str] = mapped_column(primary_key=True)  # driver | team
    ref: Mapped[str] = mapped_column(primary_key=True)
