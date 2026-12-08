"""Safe RSS/Atom fetching: host allowlist, timeout, size cap, content-type check."""

import calendar
import io
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol
from urllib.parse import urljoin, urlsplit
from zlib import decompressobj

import feedparser
import httpx

from f1_worker.resilience import CircuitBreaker

USER_AGENT = "F1InsightHub/1.0 (+news aggregator; links to original articles)"
TIMEOUT_S = 10.0
MAX_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 3
FEED_TYPES = ("xml", "rss", "atom")  # application/rss+xml, text/xml, application/atom+xml, ...


class FeedError(Exception):
    """The feed could not be fetched safely (status, host, size or content type)."""


class FeedSource(Protocol):
    @property
    def key(self) -> str: ...
    @property
    def feed_url(self) -> str: ...
    @property
    def host(self) -> str: ...


@dataclass(frozen=True)
class RawItem:
    title: str
    link: str
    summary: str
    published_at: datetime | None
    image_url: str | None


class FeedItems(list[RawItem]):
    """Parsed items; malformed=True when the XML was broken (items are what could be read)."""

    malformed: bool = False


def _published(entry: Any) -> datetime | None:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if not parsed:
        return None
    return datetime.fromtimestamp(calendar.timegm(parsed), UTC)


def _image(entry: Any) -> str | None:
    for media in (*entry.get("media_content", ()), *entry.get("media_thumbnail", ())):
        if media.get("url"):
            return str(media["url"])
    for enc in entry.get("enclosures", ()):
        if str(enc.get("type", "")).startswith("image/") and enc.get("href"):
            return str(enc["href"])
    return None


def parse_feed(body: bytes) -> FeedItems:
    # A file object, never bytes: feedparser open()s a bytes body that looks like a path.
    parsed = feedparser.parse(io.BytesIO(body))
    items = FeedItems()
    items.malformed = bool(parsed.get("bozo"))
    for e in parsed.entries:
        title, link = e.get("title"), e.get("link")
        if not title or not link:
            continue
        items.append(
            RawItem(
                title=str(title),
                link=str(link),
                summary=str(e.get("summary") or ""),
                published_at=_published(e),
                image_url=_image(e),
            )
        )
    return items


async def _read_capped(resp: httpx.Response) -> bytes:
    """Read raw bytes and decode them ourselves so neither the wire size nor the decoded size
    can pass MAX_BYTES (httpx's own decoding would inflate a whole chunk before any check)."""
    too_big = FeedError(f"feed larger than {MAX_BYTES} bytes")
    encoding = resp.headers.get("content-encoding", "identity").strip().lower()
    if encoding in ("", "identity"):
        inflater = None
    elif encoding in ("gzip", "x-gzip", "deflate"):
        inflater = decompressobj(wbits=47)  # 32 + 15: auto-detect gzip or zlib header
    else:
        raise FeedError(f"unsupported content-encoding {encoding}")
    raw_total = 0
    body = bytearray()
    async for raw in resp.aiter_raw():
        raw_total += len(raw)
        if raw_total > MAX_BYTES:
            raise too_big
        if inflater is None:
            body += raw
        else:
            body += inflater.decompress(raw, MAX_BYTES + 1 - len(body))
            if inflater.unconsumed_tail:  # output was capped: the feed is larger
                raise too_big
        if len(body) > MAX_BYTES:
            raise too_big
    return bytes(body)


class RssClient:
    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        # Redirects are followed by hand so every hop is checked against the allowlist.
        self.client = client or httpx.AsyncClient(
            timeout=TIMEOUT_S,
            follow_redirects=False,
            headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"},
        )
        self.breakers: dict[str, CircuitBreaker] = {}

    def breaker(self, key: str) -> CircuitBreaker:
        # 3 failed runs in a row (10 min apart) -> skip the source for 30 min.
        return self.breakers.setdefault(key, CircuitBreaker(3, reset_seconds=1800))

    async def _download(self, url: str, host: str) -> bytes:
        for _ in range(MAX_REDIRECTS + 1):
            if urlsplit(url).hostname != host:
                raise FeedError(f"redirect to disallowed host {urlsplit(url).hostname}")
            async with self.client.stream("GET", url) as resp:
                if resp.is_redirect:
                    url = urljoin(url, resp.headers.get("location", ""))
                    continue
                if resp.status_code != 200:
                    raise FeedError(f"http {resp.status_code}")
                ctype = resp.headers.get("content-type", "").lower()
                if ctype and not any(t in ctype for t in FEED_TYPES):
                    raise FeedError(f"unexpected content-type {ctype.split(';')[0]}")
                declared = resp.headers.get("content-length", "")
                if declared.isdigit() and int(declared) > MAX_BYTES:
                    raise FeedError(f"feed larger than {MAX_BYTES} bytes")
                return await _read_capped(resp)
        raise FeedError("too many redirects")

    async def fetch(self, source: FeedSource) -> list[RawItem]:
        """Raises FeedError/httpx errors for unusable responses; never for malformed XML."""
        return parse_feed(await self._download(source.feed_url, source.host))
