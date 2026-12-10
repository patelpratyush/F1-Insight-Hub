"""Record race and qualifying results from Jolpica into the backtest fixture (run once, by hand).

The fixture is committed so CI's backtest gate never touches the network (like Phase 1's
recorded seeds). Paced at one request per 2.5 s to stay well under Jolpica's rate limits.

    uv run python apps/worker/scripts/build_backtest_fixture.py --seasons 2014-2025
"""

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

import httpx
import pyarrow as pa
import pyarrow.parquet as pq
from f1_worker.jobs.backtest_job import FIXTURE, parse_seasons
from f1_worker.sources.jolpica import JolpicaClient, _result

PAGE = 100
PACE_S = 2.5


async def _session(
    client: JolpicaClient, year: int, path: str, key: str, kind: str
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    offset = 0
    while True:
        data = await client._get_json(f"/{year}/{path}.json?limit={PAGE}&offset={offset}")
        await asyncio.sleep(PACE_S)
        mr = data["MRData"]
        for race in mr["RaceTable"]["Races"]:
            for item in race.get(key, []):
                r = _result(kind, item)
                rows.append(
                    {
                        "season": year,
                        "round": int(race["round"]),
                        "circuit_ref": race["Circuit"]["circuitId"],
                        "session": kind,
                        "driver_ref": r.driver_ref,
                        "team_ref": r.team_ref,
                        "position": r.position,
                        "grid": r.grid,
                        "status": r.status,
                    }
                )
        offset += PAGE
        if offset >= int(mr["total"]):
            return rows


async def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seasons", default="2014-2025")
    parser.add_argument("--out", type=Path, default=FIXTURE)
    parser.add_argument("--cache-dir", type=Path, help="keep each season's rows here to resume")
    args = parser.parse_args(argv)
    # Season-wide pages are slow to serve: generous timeout, and a per-season cache to resume.
    client = JolpicaClient(
        client=httpx.AsyncClient(timeout=httpx.Timeout(90.0)), retry_wait=10.0, attempts=5
    )
    rows: list[dict[str, Any]] = []
    try:
        for year in parse_seasons(args.seasons):
            cached = args.cache_dir / f"{year}.json" if args.cache_dir else None
            if cached and cached.exists():
                season_rows = json.loads(cached.read_text())
            else:
                season_rows = await _session(client, year, "results", "Results", "R")
                season_rows += await _session(client, year, "qualifying", "QualifyingResults", "Q")
                if cached:
                    cached.parent.mkdir(parents=True, exist_ok=True)
                    cached.write_text(json.dumps(season_rows))
            rows += season_rows
            print(year, len(rows), flush=True)
    finally:
        await client.client.aclose()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows), args.out, compression="zstd")
    print(f"wrote {len(rows)} rows to {args.out} ({args.out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
