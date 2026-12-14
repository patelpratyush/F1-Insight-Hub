from datetime import UTC, datetime, timedelta

import pytest
from f1_db.models import Article, ArticleSource, ArticleTag, NewsSource
from f1_db.session import make_engine, make_session_factory
from httpx import AsyncClient
from sqlalchemy import text

BASE = datetime(2025, 5, 1, 12, tzinfo=UTC)


@pytest.fixture
async def seeded_news(pg_url: str) -> None:
    """25 articles one hour apart; every 3rd tagged driver 'piastri'; every 5th team 'alpha'.
    Two pairs share a published_at to exercise the id tiebreak."""
    engine = make_engine(pg_url)
    async with make_session_factory(engine)() as s:
        await s.execute(text("truncate article_tags, article_sources, articles, news_sources"))
        a = NewsSource(key="a", name="Outlet A", feed_url="https://a.test/f", host="a.test")
        b = NewsSource(key="b", name="Outlet B", feed_url="https://b.test/f", host="b.test")
        s.add_all([a, b])
        await s.flush()
        for i in range(25):
            at = BASE + timedelta(hours=i if i not in (11, 21) else i - 1)
            art = Article(
                canonical_url=f"https://a.test/{i}",
                title=f"Story {i}",
                excerpt=f"Excerpt {i}",
                image_url=None,
                published_at=at,
                simhash=i,
                first_source_id=a.id,
            )
            s.add(art)
            await s.flush()
            s.add(
                ArticleSource(
                    article_id=art.id, source_id=a.id, url=art.canonical_url, published_at=at
                )
            )
            if i == 24:
                s.add(
                    ArticleSource(
                        article_id=art.id, source_id=b.id, url="https://b.test/x", published_at=at
                    )
                )
            if i % 3 == 0:
                s.add(ArticleTag(article_id=art.id, kind="driver", ref="piastri"))
            if i % 5 == 0:
                s.add(ArticleTag(article_id=art.id, kind="team", ref="alpha"))
        await s.commit()
    await engine.dispose()


async def test_cursor_pagination_has_no_duplicates_or_gaps(
    client: AsyncClient, seeded_news: None
) -> None:
    seen: list[str] = []
    cursor: str | None = None
    pages = 0
    while True:
        params: dict[str, str | int] = {"limit": 7}
        if cursor:
            params["before"] = cursor
        r = await client.get("/v1/news", params=params)
        assert r.status_code == 200
        body = r.json()
        seen += [item["title"] for item in body["items"]]
        cursor = body["next_cursor"]
        pages += 1
        if cursor is None:
            break
    assert pages == 4
    assert len(seen) == 25 and len(set(seen)) == 25
    assert seen[0] == "Story 24"


async def test_item_shape_sources_and_tags(client: AsyncClient, seeded_news: None) -> None:
    r = await client.get("/v1/news", params={"limit": 1})
    assert r.headers["cache-control"].startswith("public, max-age=60")
    item = r.json()["items"][0]
    assert set(item) == {"id", "title", "excerpt", "image_url", "published_at", "sources", "tags"}
    assert item["sources"] == [
        {"name": "Outlet A", "url": "https://a.test/24"},
        {"name": "Outlet B", "url": "https://b.test/x"},
    ]
    assert item["tags"] == {"drivers": ["piastri"], "teams": []}


async def test_filter_by_driver_and_team(client: AsyncClient, seeded_news: None) -> None:
    r = await client.get("/v1/news", params={"driver": "piastri", "limit": 50})
    assert [i["title"] for i in r.json()["items"]] == [f"Story {i}" for i in range(24, -1, -3)]
    r = await client.get("/v1/news", params={"driver": "piastri", "team": "alpha"})
    assert [i["title"] for i in r.json()["items"]] == ["Story 15", "Story 0"]


@pytest.mark.parametrize(
    "cursor", ["garbage", "Zm9vfGJhcg", "MjAyNS0wNS0wMVQxMjowMDowMCswMDowMHxub3RhdXVpZA"]
)
async def test_invalid_cursor_is_422(client: AsyncClient, seeded_news: None, cursor: str) -> None:
    r = await client.get("/v1/news", params={"before": cursor})
    assert r.status_code == 422
    assert r.headers["content-type"].startswith("application/problem+json")


async def test_limit_bounds(client: AsyncClient, seeded_news: None) -> None:
    assert (await client.get("/v1/news", params={"limit": 51})).status_code == 422
    assert (await client.get("/v1/news", params={"limit": 0})).status_code == 422


async def test_news_response_never_contains_html_tags(
    client: AsyncClient, seeded_news: None
) -> None:
    r = await client.get("/v1/news", params={"limit": 50})
    assert "<" not in r.text
