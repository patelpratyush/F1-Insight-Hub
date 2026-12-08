"""p5 news: sources, articles, article sources and tags

Revision ID: 0007_p5_news
Revises: 0006_p4_admin_audit
Create Date: 2026-12-07 19:24:46.935066

"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0007_p5_news"
down_revision: str | Sequence[str] | None = "0006_p4_admin_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Public feeds published for headline syndication; we store title, a 280-char excerpt and a
# link out only. Fixed ids keep the seed idempotent across environments.
SOURCES = [
    (
        "bbc",
        "BBC Sport",
        "https://feeds.bbci.co.uk/sport/formula1/rss.xml",
        "feeds.bbci.co.uk",
    ),
    ("autosport", "Autosport", "https://www.autosport.com/rss/f1/news/", "www.autosport.com"),
    (
        "motorsport",
        "Motorsport.com",
        "https://www.motorsport.com/rss/f1/news/",
        "www.motorsport.com",
    ),
    ("racefans", "RaceFans", "https://www.racefans.net/feed/", "www.racefans.net"),
]


def upgrade() -> None:
    """Upgrade schema."""
    news_sources = op.create_table(
        "news_sources",
        sa.Column("key", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("feed_url", sa.String(), nullable=False),
        sa.Column("host", sa.String(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("last_fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_status", sa.String(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_news_sources")),
        sa.UniqueConstraint("key", name=op.f("uq_news_sources_key")),
    )
    op.create_table(
        "articles",
        sa.Column("canonical_url", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("excerpt", sa.String(), nullable=False),
        sa.Column("image_url", sa.String(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("simhash", sa.BigInteger(), nullable=False),
        sa.Column("first_source_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["first_source_id"],
            ["news_sources.id"],
            name=op.f("fk_articles_first_source_id_news_sources"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_articles")),
        sa.UniqueConstraint("canonical_url", name=op.f("uq_articles_canonical_url")),
    )
    op.create_index("ix_articles_published_at_id", "articles", ["published_at", "id"], unique=False)
    op.create_table(
        "article_sources",
        sa.Column("article_id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("url", sa.String(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["article_id"],
            ["articles.id"],
            name=op.f("fk_article_sources_article_id_articles"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["news_sources.id"],
            name=op.f("fk_article_sources_source_id_news_sources"),
        ),
        sa.PrimaryKeyConstraint("article_id", "source_id", name=op.f("pk_article_sources")),
    )
    op.create_table(
        "article_tags",
        sa.Column("article_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("ref", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["article_id"],
            ["articles.id"],
            name=op.f("fk_article_tags_article_id_articles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("article_id", "kind", "ref", name=op.f("pk_article_tags")),
    )
    op.create_index("ix_article_tags_kind_ref", "article_tags", ["kind", "ref"], unique=False)
    op.bulk_insert(
        news_sources,
        [
            {
                "id": uuid.uuid5(uuid.NAMESPACE_URL, feed_url),
                "key": key,
                "name": name,
                "feed_url": feed_url,
                "host": host,
                "active": True,
            }
            for key, name, feed_url, host in SOURCES
        ],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_article_tags_kind_ref", table_name="article_tags")
    op.drop_table("article_tags")
    op.drop_table("article_sources")
    op.drop_index("ix_articles_published_at_id", table_name="articles")
    op.drop_table("articles")
    op.drop_table("news_sources")
