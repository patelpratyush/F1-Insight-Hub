"""Save public API answers as static files, so the site keeps working when the API doesn't.

    uv run python apps/api/scripts/export_saved_data.py                        # from DATABASE_URL
    uv run python apps/api/scripts/export_saved_data.py --api-url https://...  # from a running API

Writes apps/web/public/saved: `index.json` (when it was taken, and which file answers which request)
and `d/<hash>.json` (the answers, named by content, so they can be cached for good). Answers are
stored as the API gave them, with one exception: the list of telemetry sessions names only those
saved here, since the others could not be opened.

Only the routes below are read. All are public and the same for everyone: nothing about accounts,
favourites, fantasy teams or leagues is ever requested. News is left out because the publishers'
summaries aren't ours to store. Licences: see NOTICE in the output folder.
"""

import argparse
import asyncio
import hashlib
import json
import logging
import sys
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx
from f1_api.config import Settings
from f1_api.main import create_app
from f1_core.race_sim import NEUTRAL_TRACK
from f1_core.strategy import compare, default_tyre_models, laptime, rules, simulate
from f1_core.tracks import TRACK_PROFILES

OUT = Path(__file__).resolve().parents[3] / "apps" / "web" / "public" / "saved"
NOTICE = """The files in this folder are saved answers of the F1 Insight Hub API.

Race results, standings, calendar: Jolpica-F1 (https://github.com/jolpica/jolpica-f1),
CC BY-NC-SA 4.0. Lap times, tyres, pit stops and car telemetry: OpenF1 (https://openf1.org),
CC BY-NC-SA 4.0. Weather: Open-Meteo (https://open-meteo.com), CC BY 4.0. Predictions, circuit
outlines and strategy models are F1 Insight Hub's own work on that data.

Because of those licences this data may be shared and adapted for non-commercial use only, with
credit and under the same terms. Changes made: selected, joined and resampled.

F1 Insight Hub is unofficial and is not associated with Formula 1, the FIA or any team.
"""
Get = Callable[[str, dict[str, Any]], Awaitable[httpx.Response]]


def key_for(path: str, query: dict[str, Any]) -> str:
    """The request's name in the index: parameters sorted, so their order never matters."""
    return path + ("?" + urlencode(sorted(query.items())) if query else "")


class Saver:
    def __init__(self, get: Get) -> None:
        self.get = get
        self.bodies: dict[str, bytes] = {}
        self.missing: list[str] = []

    async def save(self, path: str, optional: bool = False, **query: Any) -> Any:
        response = await self.get(path, query)
        if response.status_code != 200:
            self.missing.append(f"{response.status_code} {key_for(path, query)}")
            if optional or response.status_code == 404:
                return None
            raise SystemExit(f"{key_for(path, query)}: HTTP {response.status_code}")
        body = response.json()
        self.put(key_for(path, query), body)
        return body

    def put(self, key: str, body: Any) -> None:
        text = json.dumps(body, separators=(",", ":"), ensure_ascii=False)
        self.bodies[key] = text.encode()


def quickest(laps: list[dict[str, Any]], cars: int) -> list[str]:
    """The best valid lap of the quickest `cars` drivers, as `driver:lap`."""
    best: dict[str, dict[str, Any]] = {}
    for lap in sorted(
        (x for x in laps if x["valid"] and x["lap_time_ms"]), key=lambda x: x["lap_time_ms"]
    ):
        best.setdefault(lap["driver"]["ref"], lap)
    return [f"{ref}:{lap['lap_number']}" for ref, lap in list(best.items())[:cars]]


async def save_telemetry(api: Saver, season: int, rnd: int, kind: str, cars: int) -> bool:
    base = f"/v1/telemetry/{season}/{rnd}/{kind}"
    laps = await api.save(f"{base}/laps", optional=True)
    if not laps or "laps" not in laps:
        return False
    picks = quickest(laps["laps"], cars)
    await api.save(f"{base}/circuit", optional=True)
    for a in picks:
        driver, lap = a.split(":")
        await api.save(f"{base}/track", driver=driver, lap=lap)
        await api.save(f"{base}/path", optional=True, driver=driver, lap=lap)
        for b in picks:  # both orders: the visitor chooses which lap is the reference
            await api.save(f"{base}/compare", a=a, b=b)
            if b != a:
                await api.save(f"{base}/corners", optional=True, a=a, b=b)
    return bool(picks)


def strategy_model() -> dict[str, Any]:
    """What the browser needs to run the strategy model itself. Its numbers live in f1_core."""

    def tyres(profile: Any) -> list[dict[str, Any]]:
        return [asdict(t) for t in default_tyre_models(profile).values()]

    return {
        "base_lap_s": laptime.StrategyParams.base_lap_s,
        "vsc_probability": laptime.StrategyParams.vsc_probability,
        "lap_noise_s": laptime.StrategyParams.lap_noise_s,
        "pit_time_sigma_s": laptime.StrategyParams.pit_time_sigma_s,
        "cliff_s_per_lap": laptime.CLIFF_S_PER_LAP,
        "wrong_tyre_penalty_s": laptime.WRONG_TYRE_PENALTY_S,
        "sc_laps": simulate.SC_LAPS,
        "vsc_laps": simulate.VSC_LAPS,
        "sc_pit_saving": simulate.SC_PIT_SAVING,
        "vsc_pit_saving": simulate.VSC_PIT_SAVING,
        "max_stops": rules.MAX_STOPS,
        "tie_s": compare.TIE_S,
        "equivalent_s": compare.EQUIVALENT_S,
        "sigmas": compare.SIGMAS,
        "min_races": compare.MIN_RACES,
        "neutral": tyres(NEUTRAL_TRACK),
        "circuits": {ref: tyres(p) for ref, p in sorted(TRACK_PROFILES.items())},
    }


async def collect(api: Saver, seasons: list[int], sessions: list[str], cars: int) -> dict[str, Any]:
    teams: set[str] = set()
    drivers: set[str] = set()
    for season in [None, *seasons]:  # None: the page asks for "the current one"
        q: dict[str, Any] = {} if season is None else {"season": season}
        await api.save("/v1/calendar", **q)
        for board in ("drivers", "constructors"):
            for row in await api.save(f"/v1/standings/{board}", optional=True, **q) or []:
                teams.add(row["team"]["ref"])
                if "driver" in row:
                    drivers.add(row["driver"]["ref"])
    for season in seasons:
        for race in json.loads(api.bodies[key_for("/v1/calendar", {"season": season})]):
            rnd = race["round"]
            await api.save(f"/v1/races/{season}/{rnd}")
            await api.save(f"/v1/races/{season}/{rnd}/strategy", optional=True)
            await api.save(f"/v1/strategy/tracks/{season}/{rnd}")
            run = await api.save(f"/v1/predictions/{season}/{rnd}", optional=True)
            if run:
                await api.save(f"/v1/predictions/{season}/{rnd}/history", optional=True)
    calendar = json.loads(api.bodies[key_for("/v1/calendar", {"season": max(seasons)})])
    # The simulation behind a prediction is 60 times the size of the prediction: newest race only.
    for race in sorted(calendar, key=lambda r: -r["round"]):
        key = key_for(f"/v1/predictions/{race['season']}/{race['round']}", {})
        if key in api.bodies:
            run_id = json.loads(api.bodies[key])["id"]
            await api.save(f"/v1/predictions/runs/{run_id}/simulation", optional=True)
            await api.save(f"/v1/predictions/runs/{run_id}/explanation", optional=True)
            break
    for ref in sorted(teams):
        await api.save(f"/v1/teams/{ref}")
    for ref in sorted(drivers):
        await api.save(f"/v1/drivers/{ref}")
    await api.save("/v1/meta/freshness")
    await api.save("/v1/predictions/backtests")

    kept = set()
    for spec in sessions:
        year, number, kind = spec.split("/")
        if await save_telemetry(api, int(year), int(number), kind, cars):
            kept.add((int(year), int(number), kind))
        else:
            print(f"No telemetry for {spec}; left out")
    for season in seasons:
        listed = await api.get("/v1/telemetry/sessions", {"season": season})
        if listed.status_code == 200:
            mine = [r for r in listed.json() if (season, r["round"], r["type"]) in kept]
            api.put(key_for("/v1/telemetry/sessions", {"season": season}), mine)
    return {"sessions": sorted("/".join(map(str, k)) for k in kept)}


def write(api: Saver, extra: dict[str, Any], out: Path, now: datetime) -> dict[str, Any]:
    files: dict[str, str] = {}
    wanted: dict[str, bytes] = {}
    for key, body in sorted(api.bodies.items()):
        digest = hashlib.sha256(body).hexdigest()[:20]
        files[key] = digest
        wanted[f"{digest}.json"] = body
    index = {
        "version": 1,
        "taken_at": now.isoformat(timespec="seconds"),
        "notice": "NOTICE.txt",
        **extra,
        "files": files,
    }
    data = out / "d"
    data.mkdir(parents=True, exist_ok=True)
    for old in data.glob("*.json"):
        if old.name not in wanted:
            old.unlink()
    for name, body in wanted.items():
        (data / name).write_bytes(body)
    (out / "strategy-model.json").write_text(json.dumps(strategy_model(), separators=(",", ":")))
    (out / "NOTICE.txt").write_text(NOTICE)
    # Last, so an interrupted export never names a file that isn't there.
    (out / "index.json").write_text(json.dumps(index, separators=(",", ":")) + "\n")
    return index


async def main(args: argparse.Namespace) -> int:
    logging.getLogger("httpx").setLevel(logging.WARNING)
    count = 0

    async def patiently(ask: Callable[[], Awaitable[httpx.Response]]) -> httpx.Response:
        for _ in range(5):
            response = await ask()
            if response.status_code != 429:
                break
            await asyncio.sleep(float(response.headers.get("retry-after", 5)) + 1)
        return response

    if args.api_url:
        async with httpx.AsyncClient(base_url=args.api_url, timeout=60) as remote:

            async def over_http(path: str, query: dict[str, Any]) -> httpx.Response:
                return await patiently(lambda: remote.get(path, params=query))

            api = Saver(over_http)
            extra = await collect(api, args.seasons, args.sessions, args.cars)
    else:
        app = create_app(Settings(redis_url="", response_cache_ttl=0))

        async def here(path: str, query: dict[str, Any]) -> httpx.Response:
            nonlocal count
            count += 1
            # Its own rate limiter would slow this down: every request is a new visitor.
            who = (f"10.0.{count // 250 % 250}.{count % 250}", 1)
            transport = httpx.ASGITransport(app=app, client=who)
            async with httpx.AsyncClient(transport=transport, base_url="http://api") as local:
                return await local.get(path, params=query)

        async with app.router.lifespan_context(app):
            api = Saver(here)
            extra = await collect(api, args.seasons, args.sessions, args.cars)
    index = write(api, extra, args.out, datetime.now(UTC))
    size = sum(f.stat().st_size for f in args.out.rglob("*") if f.is_file())
    print(f"{len(index['files'])} answers, {size / 1e6:.1f} MB, sessions {index['sessions']}")
    if api.missing:
        print(f"{len(api.missing)} not available, e.g. {', '.join(sorted(api.missing)[:4])}")
    return 0


if __name__ == "__main__":
    this_year = datetime.now(UTC).year
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument("--api-url", help="read from this API instead of the database")
    p.add_argument("--seasons", type=int, nargs="+", default=[this_year - 1, this_year])
    p.add_argument(
        "--sessions",
        nargs="*",
        default=["2026/23/Q", "2026/6/Q", "2025/3/Q"],
        help="telemetry to keep, as season/round/type",
    )
    p.add_argument("--cars", type=int, default=3, help="drivers kept per session")
    p.add_argument("--out", type=Path, default=OUT)
    sys.exit(asyncio.run(main(p.parse_args())))
