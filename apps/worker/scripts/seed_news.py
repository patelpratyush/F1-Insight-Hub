"""Seed news articles from the recorded RSS fixtures (deterministic, no network; used by the
CI e2e job and local load runs). Run after seed_browse.py so driver tags resolve.

    uv run python apps/worker/scripts/seed_news.py [--fixtures apps/worker/tests/fixtures]
"""

import argparse
import asyncio
import os
from pathlib import Path

import httpx
from f1_db.models import NewsSource
from f1_db.session import make_engine, make_session_factory
from f1_worker.jobs.news import ingest_news, load_aliases
from f1_worker.sources.rss import RssClient
from sqlalchemy.dialects.postgresql import insert

FEEDS = {
    "e2e-a": ("feeds.example.com", "https://feeds.example.com/f1.xml", "feed_ok.xml"),
    "e2e-b": ("news.example.org", "https://news.example.org/rss", "feed_dupe_b.xml"),
}


async def main(fixtures: Path) -> None:
    engine = make_engine(os.environ["DATABASE_URL"])
    factory = make_session_factory(engine)
    async with factory() as s:
        for key, (host, url, _) in FEEDS.items():
            await s.execute(
                insert(NewsSource)
                .values(key=key, name=f"Example {key[-1].upper()}", feed_url=url, host=host)
                .on_conflict_do_nothing(index_elements=["key"])
            )
        await s.commit()
    bodies = {url: (fixtures / name).read_bytes() for _, url, name in FEEDS.values()}

    def handler(req: httpx.Request) -> httpx.Response:
        body = bodies.get(str(req.url))
        if body is None:  # the real seeded sources: never fetched here
            return httpx.Response(404)
        # A stream, not content=: the client reads raw bytes itself (aiter_raw).
        ctype = {"content-type": "application/rss+xml"}
        return httpx.Response(200, headers=ctype, stream=httpx.ByteStream(body))

    client = RssClient(httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    created = await ingest_news(factory, client, await load_aliases(factory))
    print(f"seeded {created} articles")
    await client.client.aclose()
    await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--fixtures", type=Path, default=Path(__file__).parents[1] / "tests" / "fixtures"
    )
    asyncio.run(main(parser.parse_args().fixtures))
