import gzip
import zlib
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path

import httpx
import pytest
import respx
from f1_core.news.aliases import AliasIndex
from f1_db.models import Article, ArticleSource, ArticleTag, Driver, NewsSource, Team
from f1_worker.jobs.news import ingest_news, load_aliases, safe_image, safe_link
from f1_worker.sources.rss import MAX_BYTES, USER_AGENT, RssClient, parse_feed
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

FIX = Path(__file__).parent / "fixtures"
RSS = {"content-type": "application/rss+xml; charset=utf-8"}


@dataclass
class D:
    ref: str
    given_name: str
    family_name: str
    code: str | None


@dataclass
class T:
    ref: str
    name: str


ALIASES = AliasIndex.build(
    [
        D("max_verstappen", "Max", "Verstappen", "VER"),
        D("leclerc", "Charles", "Leclerc", "LEC"),
        D("hamilton", "Lewis", "Hamilton", "HAM"),
        D("norris", "Lando", "Norris", "NOR"),
    ],
    [T("ferrari", "Ferrari"), T("williams", "Williams")],
)

SOURCES = {
    "a": ("feeds.example.com", "https://feeds.example.com/f1.xml"),
    "b": ("news.example.org", "https://news.example.org/rss"),
    "c": ("bad.example.net", "https://bad.example.net/feed"),
    "h": ("hostile.example.net", "https://hostile.example.net/rss"),
}


def feed(name: str) -> httpx.Response:
    return httpx.Response(200, headers=RSS, content=(FIX / name).read_bytes())


@pytest.fixture
async def sf(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    async with session_factory() as s:
        await s.execute(text("truncate article_tags, article_sources, articles, news_sources"))
        await s.commit()
    yield session_factory


async def add_sources(sf: async_sessionmaker[AsyncSession], *keys: str) -> None:
    async with sf() as s:
        for key in keys:
            host, url = SOURCES[key]
            s.add(NewsSource(key=key, name=key.upper(), feed_url=url, host=host))
        await s.commit()


async def count(sf: async_sessionmaker[AsyncSession], model: type) -> int:
    async with sf() as s:
        return int((await s.execute(select(func.count()).select_from(model))).scalar_one())


async def status(sf: async_sessionmaker[AsyncSession], key: str) -> str | None:
    async with sf() as s:
        src = (await s.execute(select(NewsSource).where(NewsSource.key == key))).scalar_one()
        assert src.last_fetched_at is not None
        return src.last_status


async def articles(sf: async_sessionmaker[AsyncSession]) -> dict[str, Article]:
    async with sf() as s:
        return {a.canonical_url: a for a in (await s.execute(select(Article))).scalars()}


async def sources_of(sf: async_sessionmaker[AsyncSession], url: str) -> set[str]:
    async with sf() as s:
        rows = await s.execute(
            select(NewsSource.key)
            .join(ArticleSource, ArticleSource.source_id == NewsSource.id)
            .join(Article, Article.id == ArticleSource.article_id)
            .where(Article.canonical_url == url)
        )
        return set(rows.scalars())


@respx.mock
async def test_ingest_ok_feed_creates_articles_with_tags(
    sf: async_sessionmaker[AsyncSession],
) -> None:
    await add_sources(sf, "a")
    route = respx.get(SOURCES["a"][1]).mock(return_value=feed("feed_ok.xml"))
    assert await ingest_news(sf, RssClient(), ALIASES) == 3
    assert route.calls[0].request.headers["user-agent"] == USER_AGENT
    arts = await articles(sf)
    assert set(arts) == {
        "https://feeds.example.com/news/1",
        "https://feeds.example.com/news/2",
        "https://feeds.example.com/news/3",
    }
    first = arts["https://feeds.example.com/news/1"]
    assert first.excerpt == "Max Verstappen held off Leclerc & Ferrari in the closing laps."
    assert first.image_url == "https://img.example.com/1.jpg"
    assert first.published_at.isoformat() == "2025-05-25T15:30:00+00:00"
    assert arts["https://feeds.example.com/news/2"].image_url is None  # http image refused
    async with sf() as s:
        tags = {
            (t.kind, t.ref)
            for t in (
                await s.execute(select(ArticleTag).where(ArticleTag.article_id == first.id))
            ).scalars()
        }
    assert tags == {("driver", "max_verstappen"), ("driver", "leclerc"), ("team", "ferrari")}
    assert await status(sf, "a") == "ok: 3 items"


@respx.mock
async def test_same_url_with_utm_params_is_one_article(
    sf: async_sessionmaker[AsyncSession],
) -> None:
    await add_sources(sf, "a", "b")
    respx.get(SOURCES["a"][1]).mock(return_value=feed("feed_ok.xml"))
    respx.get(SOURCES["b"][1]).mock(return_value=feed("feed_dupe_b.xml"))
    await ingest_news(sf, RssClient(), ALIASES)
    assert await sources_of(sf, "https://feeds.example.com/news/2") == {"a", "b"}


@respx.mock
async def test_near_duplicate_from_second_source_attaches_source_not_article(
    sf: async_sessionmaker[AsyncSession],
) -> None:
    await add_sources(sf, "a", "b")
    respx.get(SOURCES["a"][1]).mock(return_value=feed("feed_ok.xml"))
    respx.get(SOURCES["b"][1]).mock(return_value=feed("feed_dupe_b.xml"))
    assert await ingest_news(sf, RssClient(), ALIASES) == 4  # 3 from a + Norris from b
    arts = await articles(sf)
    assert "https://news.example.org/story/abc" not in arts
    assert "https://news.example.org/story/norris" in arts
    assert await sources_of(sf, "https://feeds.example.com/news/1") == {"a", "b"}
    assert await count(sf, ArticleSource) == 6


@respx.mock
async def test_malformed_feed_is_survived_and_status_recorded(
    sf: async_sessionmaker[AsyncSession],
) -> None:
    await add_sources(sf, "a", "c", "h")
    respx.get(SOURCES["a"][1]).mock(return_value=feed("feed_ok.xml"))
    respx.get(SOURCES["c"][1]).mock(return_value=feed("feed_malformed.xml"))
    respx.get(SOURCES["h"][1]).mock(
        return_value=httpx.Response(
            200, headers={"content-type": "text/html"}, content=b"<html>nope</html>"
        )
    )
    assert await ingest_news(sf, RssClient(), ALIASES) == 3
    assert (await status(sf, "c") or "").startswith("malformed")
    assert (await status(sf, "h") or "").startswith("error: unexpected content-type")


@respx.mock
async def test_hostile_content_is_sanitised(sf: async_sessionmaker[AsyncSession]) -> None:
    await add_sources(sf, "h")
    respx.get(SOURCES["h"][1]).mock(return_value=feed("feed_hostile.xml"))
    assert await ingest_news(sf, RssClient(), ALIASES) == 2  # javascript:/data:/ftp skipped
    arts = await articles(sf)
    assert set(arts) == {"https://hostile.example.net/a", "https://hostile.example.net/b"}
    a = arts["https://hostile.example.net/a"]
    assert a.title == "Leclerc on pole again"
    assert a.excerpt == "Great lap more"
    assert a.image_url is None  # javascript: image
    assert arts["https://hostile.example.net/b"].image_url is None  # denylisted pixel host
    for art in arts.values():
        for value in (art.title, art.excerpt):
            assert "<" not in value and "script" not in value and "javascript" not in value


@respx.mock
async def test_oversized_feed_is_aborted(sf: async_sessionmaker[AsyncSession]) -> None:
    await add_sources(sf, "a")
    chunk = b"<!-- padding -->" * 4096

    async def body() -> AsyncIterator[bytes]:
        for _ in range(MAX_BYTES // len(chunk) + 2):  # streamed, no content-length header
            yield chunk

    respx.get(SOURCES["a"][1]).mock(return_value=httpx.Response(200, headers=RSS, content=body()))
    assert await ingest_news(sf, RssClient(), ALIASES) == 0
    assert (await status(sf, "a") or "").startswith("error: feed larger than")


@respx.mock
async def test_declared_oversized_feed_is_rejected_before_reading(
    sf: async_sessionmaker[AsyncSession],
) -> None:
    await add_sources(sf, "a")
    respx.get(SOURCES["a"][1]).mock(
        return_value=httpx.Response(200, headers=RSS, content=b"x" * (MAX_BYTES + 1))
    )
    assert await ingest_news(sf, RssClient(), ALIASES) == 0
    assert (await status(sf, "a") or "").startswith("error: feed larger than")


@respx.mock
async def test_redirect_to_other_host_is_rejected(sf: async_sessionmaker[AsyncSession]) -> None:
    await add_sources(sf, "a")
    respx.get(SOURCES["a"][1]).mock(
        return_value=httpx.Response(302, headers={"location": "https://evil.example.com/f.xml"})
    )
    evil = respx.get("https://evil.example.com/f.xml").mock(return_value=feed("feed_ok.xml"))
    assert await ingest_news(sf, RssClient(), ALIASES) == 0
    assert not evil.called
    assert (await status(sf, "a") or "").startswith("error: redirect to disallowed host")


@respx.mock
async def test_same_host_redirect_is_followed(sf: async_sessionmaker[AsyncSession]) -> None:
    await add_sources(sf, "a")
    respx.get(SOURCES["a"][1]).mock(
        return_value=httpx.Response(301, headers={"location": "/moved.xml"})
    )
    respx.get("https://feeds.example.com/moved.xml").mock(return_value=feed("feed_ok.xml"))
    assert await ingest_news(sf, RssClient(), ALIASES) == 3


@respx.mock
async def test_rerun_is_idempotent(sf: async_sessionmaker[AsyncSession]) -> None:
    await add_sources(sf, "a", "b")
    respx.get(SOURCES["a"][1]).mock(return_value=feed("feed_ok.xml"))
    respx.get(SOURCES["b"][1]).mock(return_value=feed("feed_dupe_b.xml"))
    client = RssClient()
    assert await ingest_news(sf, client, ALIASES) == 4
    counts = (await count(sf, Article), await count(sf, ArticleSource), await count(sf, ArticleTag))
    assert await ingest_news(sf, client, ALIASES) == 0
    after = (await count(sf, Article), await count(sf, ArticleSource), await count(sf, ArticleTag))
    assert after == counts


@respx.mock
async def test_one_failing_source_does_not_block_others(
    sf: async_sessionmaker[AsyncSession],
) -> None:
    await add_sources(sf, "a", "b")
    respx.get(SOURCES["a"][1]).mock(return_value=httpx.Response(503))
    respx.get(SOURCES["b"][1]).mock(side_effect=httpx.ConnectTimeout("slow"))
    await add_sources(sf, "h")
    respx.get(SOURCES["h"][1]).mock(return_value=feed("feed_hostile.xml"))
    assert await ingest_news(sf, RssClient(), ALIASES) == 2
    assert await status(sf, "a") == "error: http 503"
    assert (await status(sf, "b") or "").startswith("error:")


@respx.mock
async def test_inactive_sources_and_open_circuit_are_skipped(
    sf: async_sessionmaker[AsyncSession],
) -> None:
    await add_sources(sf, "a", "b")
    async with sf() as s:
        src = (await s.execute(select(NewsSource).where(NewsSource.key == "b"))).scalar_one()
        src.active = False
        await s.commit()
    bad = respx.get(SOURCES["a"][1]).mock(return_value=httpx.Response(500))
    other = respx.get(SOURCES["b"][1]).mock(return_value=feed("feed_dupe_b.xml"))
    client = RssClient()
    for _ in range(4):
        await ingest_news(sf, client, ALIASES)
    assert not other.called
    assert bad.call_count == 3  # breaker opens after 3 consecutive failures
    assert await status(sf, "a") == "error: circuit open"


REAL_DECOMPRESSOBJ = zlib.decompressobj  # saved before monkeypatching the module


class SpyInflater:
    """Wraps zlib's decompressor to record the largest decoded size ever held."""

    peak = 0

    def __init__(self, wbits: int) -> None:
        self.inner = REAL_DECOMPRESSOBJ(wbits=wbits)
        self.total = 0

    def decompress(self, data: bytes, max_length: int = 0) -> bytes:
        out = self.inner.decompress(data, max_length)
        self.total += len(out)
        SpyInflater.peak = max(SpyInflater.peak, self.total)
        return out

    @property
    def unconsumed_tail(self) -> bytes:
        return self.inner.unconsumed_tail


@respx.mock
async def test_gzip_bomb_is_aborted_within_cap(
    sf: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> None:
    import f1_worker.sources.rss as rss_mod

    monkeypatch.setattr(rss_mod, "decompressobj", SpyInflater)
    await add_sources(sf, "a")
    bomb = gzip.compress(b"\0" * (50 * 1024 * 1024))
    assert len(bomb) < MAX_BYTES
    route = respx.get(SOURCES["a"][1]).mock(
        return_value=httpx.Response(200, headers={**RSS, "content-encoding": "gzip"}, content=bomb)
    )
    assert await ingest_news(sf, RssClient(), ALIASES) == 0
    assert route.calls[0].request.headers["accept-encoding"] == "identity"
    assert (await status(sf, "a") or "").startswith("error: feed larger than")
    assert 0 < SpyInflater.peak <= MAX_BYTES + 1


@respx.mock
async def test_gzip_feed_within_cap_is_decoded(sf: async_sessionmaker[AsyncSession]) -> None:
    await add_sources(sf, "a")
    body = gzip.compress((FIX / "feed_ok.xml").read_bytes())
    respx.get(SOURCES["a"][1]).mock(
        return_value=httpx.Response(200, headers={**RSS, "content-encoding": "gzip"}, content=body)
    )
    assert await ingest_news(sf, RssClient(), ALIASES) == 3


@respx.mock
async def test_unknown_content_encoding_is_rejected(sf: async_sessionmaker[AsyncSession]) -> None:
    await add_sources(sf, "a")
    respx.get(SOURCES["a"][1]).mock(
        return_value=httpx.Response(200, headers={**RSS, "content-encoding": "br"}, content=b"x")
    )
    assert await ingest_news(sf, RssClient(), ALIASES) == 0
    assert await status(sf, "a") == "error: unsupported content-encoding br"


def test_body_that_looks_like_a_path_is_not_opened(tmp_path: Path) -> None:
    secret = tmp_path / "feed.xml"
    secret.write_bytes((FIX / "feed_ok.xml").read_bytes())
    assert parse_feed(str(secret).encode()) == []


async def test_load_aliases_from_db(session_factory: async_sessionmaker[AsyncSession]) -> None:
    async with session_factory() as s:
        s.add(Driver(ref="news_alias_d", given_name="Oscar", family_name="Piastrí", code="PIA"))
        s.add(Team(ref="news_alias_t", name="Zeta F1 Team"))
        await s.commit()
    idx = await load_aliases(session_factory)
    assert idx.drivers["piastri"] == "news_alias_d"
    assert idx.codes["PIA"] == "news_alias_d"
    assert idx.teams["zeta"] == "news_alias_t"


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("http://Feeds.example.com/x/?utm_source=a", "https://feeds.example.com/x"),
        ("javascript:alert(1)", None),
        ("JAVASCRIPT:alert(1)", None),
        ("data:text/html,x", None),
        ("https:///no-host", None),
        ("//example.com/x", None),
        ("/relative", None),
        ("", None),
    ],
)
def test_safe_link(url: str, expected: str | None) -> None:
    assert safe_link(url) == expected


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://img.example.com/a.jpg", "https://img.example.com/a.jpg"),
        ("http://img.example.com/a.jpg", None),
        ("javascript:alert(1)", None),
        ("https:///a.jpg", None),
        ("https://pixel.wp.com/g.gif", None),
        (None, None),
    ],
)
def test_safe_image(url: str | None, expected: str | None) -> None:
    assert safe_image(url) == expected
