"""Nightly upstream canary: one real call per source through our parsers.

    uv run python apps/worker/scripts/upstream_canary.py

Exits 1 when a source fails or returns something our parsers cannot read (schema drift).
Uses the previous season so the data is complete. Network access is the point here; the
test suite never calls upstream.
"""

import asyncio
import sys
from collections.abc import Awaitable, Callable, Sized
from datetime import UTC, datetime

from f1_worker.sources.jolpica import JolpicaClient
from f1_worker.sources.openf1 import OpenF1Client


async def main() -> int:
    year = datetime.now(UTC).year - 1
    failures: list[str] = []
    jolpica, openf1 = JolpicaClient(), OpenF1Client()
    checks: dict[str, Callable[[], Awaitable[Sized]]] = {
        "jolpica calendar": lambda: jolpica.calendar(year),
        "jolpica driver standings": lambda: jolpica.driver_standings(year),
        "jolpica results r1": lambda: jolpica.results(year, 1),
        "openf1 sessions": lambda: openf1.sessions(year),
    }
    try:
        for name, call in checks.items():
            try:
                rows = await call()
                if not rows:
                    failures.append(f"{name}: empty")
                print(f"ok  {name}: {len(rows)} rows")
            except Exception as exc:  # report every source, then fail once
                failures.append(f"{name}: {type(exc).__name__}: {exc}")
    finally:
        await jolpica.client.aclose()
        await openf1.client.aclose()
    for f in failures:
        print(f"FAIL {f}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
