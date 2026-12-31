import asyncio
import io
import time
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime

import boto3
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from asgi_lifespan import LifespanManager
from f1_api.config import Settings
from f1_api.main import create_app
from f1_core.telemetry.resample import RawLap, resample_lap
from f1_db.models import (
    Driver,
    LapRecord,
    Race,
    RaceSession,
    Season,
    TelemetryIndex,
    TelemetryStatus,
)
from f1_db.session import make_engine, make_session_factory
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text, update
from sqlalchemy.ext.asyncio import AsyncSession

YEAR = 2024
BASE = f"/v1/telemetry/{YEAR}/1/R"
COLUMNS = ("distance_m", "time_s", "speed_kph", "throttle_pct", "brake", "gear", "rpm", "x", "y")


def parquet(seconds: float, speed: float) -> bytes:
    n = 400
    t = np.linspace(0, seconds, n)
    lap = resample_lap(
        RawLap(
            t_s=t,
            speed_kph=np.full(n, speed),
            throttle_pct=np.full(n, 95.0),
            brake=np.zeros(n, dtype=bool),
            gear=np.full(n, 7, dtype=np.int64),
            rpm=np.full(n, 11000.0),
            x=np.cos(t),
            y=np.sin(t),
            lap_time_ms=int(seconds * 1000),
        )
    )
    buf = io.BytesIO()
    pq.write_table(pa.table({c: getattr(lap, c) for c in COLUMNS}), buf, compression="zstd")
    return buf.getvalue()


@pytest.fixture
def bucket(s3_endpoint: str) -> str:
    name = f"t-{uuid.uuid4().hex[:12]}"
    s3 = boto3.client(
        "s3",
        endpoint_url=s3_endpoint,
        aws_access_key_id="test",
        aws_secret_access_key="test12345",  # noqa: S106 - throwaway test container
        region_name="us-east-1",
    )
    for attempt in range(30):
        try:
            s3.create_bucket(Bucket=name)
            break
        except Exception:
            if attempt == 29:
                raise
            time.sleep(1)
    return name


@pytest.fixture
async def app(settings: Settings, s3_endpoint: str, bucket: str) -> AsyncIterator[FastAPI]:
    cfg = settings.model_copy(
        update={
            "s3_endpoint": s3_endpoint,
            "s3_access_key": "test",
            "s3_secret_key": "test12345",
            "s3_bucket": bucket,
        }
    )
    application = create_app(cfg)
    async with LifespanManager(application):
        yield application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
async def seeded(app: FastAPI, pg_url: str) -> None:
    store = app.state.store
    store.put_bytes("telemetry/2024/1/R/norris/12.parquet", parquet(90.0, 200.0), "x")
    store.put_bytes("telemetry/2024/1/R/max_verstappen/12.parquet", parquet(90.2, 199.6), "x")
    engine = make_engine(pg_url)
    async with make_session_factory(engine)() as s:
        await s.execute(text("truncate seasons, drivers, teams cascade"))
        season = Season(year=YEAR)
        nor = Driver(ref="norris", code="NOR", given_name="Lando", family_name="Norris", number=4)
        ver = Driver(
            ref="max_verstappen", code="VER", given_name="Max", family_name="Verstappen", number=1
        )
        s.add_all([season, nor, ver])
        await s.flush()
        race = Race(
            season_id=season.id,
            round=1,
            name="Bahrain GP",
            circuit_name="Sakhir",
            race_date=date(YEAR, 3, 2),
        )
        s.add(race)
        await s.flush()
        r = RaceSession(
            race_id=race.id,
            type="R",
            status="finished",
            starts_at=datetime(YEAR, 3, 2, 15, tzinfo=UTC),
        )
        q = RaceSession(
            race_id=race.id,
            type="Q",
            status="finished",
            starts_at=datetime(YEAR, 3, 1, 16, tzinfo=UTC),
        )
        s.add_all([r, q])
        await s.flush()
        s.add_all(
            [
                TelemetryStatus(race_session_id=r.id, status="ready"),
                TelemetryStatus(race_session_id=q.id, status="processing"),
            ]
        )

        def rec(d: Driver, n: int, ms: int | None, pit_out: bool = False) -> LapRecord:
            return LapRecord(
                race_session_id=r.id,
                driver_id=d.id,
                lap_number=n,
                lap_time_ms=ms,
                s1_ms=30000,
                s2_ms=30000,
                s3_ms=None if ms is None else ms - 60000,
                is_pit_out=pit_out,
                compound="SOFT",
            )

        s.add_all(
            [
                rec(nor, 12, 90000),
                rec(ver, 12, 90200),
                rec(nor, 13, 99000, pit_out=True),
                rec(ver, 14, 89900),  # valid timing but no telemetry file (e.g. deleted lap)
            ]
        )
        for d, key in ((nor, "norris"), (ver, "max_verstappen")):
            s.add(
                TelemetryIndex(
                    race_session_id=r.id,
                    driver_id=d.id,
                    lap_number=12,
                    object_key=f"telemetry/2024/1/R/{key}/12.parquet",
                    points=500,
                    quality="good",
                    lap_time_ms=90000 if key == "norris" else 90200,
                )
            )
        await s.commit()
    await engine.dispose()


async def test_laps_202_while_processing(client: AsyncClient, seeded: None) -> None:
    r = await client.get(f"/v1/telemetry/{YEAR}/1/Q/laps")
    assert r.status_code == 202 and r.headers["retry-after"] == "15"
    assert r.json() == {"status": "processing"}


@pytest.mark.parametrize(
    ("state", "code", "says"),
    [
        ("waiting", 202, '{"status":"waiting"}'),
        ("missing", 404, "has no complete lap data for this session"),
        ("failed", 404, "Something went wrong on our side"),
    ],
)
async def test_says_why_a_session_has_no_laps(
    client: AsyncClient, pg_url: str, seeded: None, state: str, code: int, says: str
) -> None:
    engine = make_engine(pg_url)
    async with engine.begin() as c:
        await c.execute(
            update(TelemetryStatus)
            .where(TelemetryStatus.status == "processing")
            .values(status=state, error="cars [1, 4] at line 12")
        )
    await engine.dispose()
    r = await client.get(f"/v1/telemetry/{YEAR}/1/Q/laps")
    assert r.status_code == code and says in r.text and "line 12" not in r.text
    rows = (await client.get("/v1/telemetry/sessions", params={"season": YEAR})).json()
    assert {r["type"]: r["telemetry_status"] for r in rows}["Q"] == state


async def test_unknown_session_is_404(client: AsyncClient, seeded: None) -> None:
    assert (await client.get(f"/v1/telemetry/{YEAR}/9/R/laps")).status_code == 404


async def test_laps_endpoint_marks_invalid_laps(client: AsyncClient, seeded: None) -> None:
    r = await client.get(f"{BASE}/laps")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ready"
    rows = {(x["driver"]["ref"], x["lap_number"]): x for x in body["laps"]}
    assert rows[("norris", 12)]["valid"] is True
    assert rows[("norris", 13)]["valid"] is False and rows[("norris", 13)]["pit_out"] is True
    assert rows[("max_verstappen", 14)]["valid"] is False  # no telemetry: not comparable
    assert rows[("norris", 12)]["sectors_ms"] == [30000, 30000, 30000]
    assert rows[("norris", 12)]["sector_colors"] == ["purple", "purple", "purple"]
    assert r.headers["cache-control"] == "public, max-age=31536000, immutable"


async def test_compare_returns_aligned_channels_and_delta(
    client: AsyncClient, seeded: None
) -> None:
    r = await client.get(f"{BASE}/compare", params={"a": "norris:12", "b": "max_verstappen:12"})
    assert r.status_code == 200
    body = r.json()
    assert len(body["distance_m"]) == len(body["a"]["speed_kph"]) == len(body["delta_s"])
    assert body["truncated"] is False and body["quality"] == "good"
    assert body["delta_s"][-1] == pytest.approx(0.2, abs=0.01)
    assert r.headers["cache-control"].endswith("immutable")
    etag = r.headers["etag"]
    assert etag.startswith('"') and not etag.startswith("W/")
    again = await client.get(
        f"{BASE}/compare",
        params={"a": "norris:12", "b": "max_verstappen:12"},
        headers={"If-None-Match": etag},
    )
    assert again.status_code == 304


@pytest.mark.parametrize("a", ["nor", "nor:x", ":3", "nor:3:4", "nor:-1", "NOR:3", "n:3"])
async def test_malformed_lap_ref_is_422(client: AsyncClient, seeded: None, a: str) -> None:
    r = await client.get(f"{BASE}/compare", params={"a": a, "b": "max_verstappen:12"})
    assert r.status_code == 422
    assert r.headers["content-type"].startswith("application/problem+json")


async def test_invalid_lap_is_422(client: AsyncClient, seeded: None) -> None:
    r = await client.get(f"{BASE}/compare", params={"a": "norris:13", "b": "max_verstappen:12"})
    assert r.status_code == 422


async def test_missing_telemetry_is_404_problem(client: AsyncClient, seeded: None) -> None:
    for a in ("max_verstappen:14", "norris:55"):
        r = await client.get(f"{BASE}/compare", params={"a": a, "b": "norris:12"})
        assert r.status_code == 404
        assert r.headers["content-type"].startswith("application/problem+json")


async def test_track_returns_xy(client: AsyncClient, seeded: None) -> None:
    r = await client.get(f"{BASE}/track", params={"driver": "norris", "lap": 12})
    assert r.status_code == 200
    body = r.json()
    assert len(body["x"]) == len(body["y"]) == 500


async def test_sessions_list_includes_status(client: AsyncClient, seeded: None) -> None:
    rows = (await client.get("/v1/telemetry/sessions", params={"season": YEAR})).json()
    assert {(r["round"], r["type"], r["telemetry_status"]) for r in rows} == {
        (1, "R", "ready"),
        (1, "Q", "processing"),
    }


async def test_parquet_decoded_once_for_concurrent_requests(
    app: FastAPI, client: AsyncClient, seeded: None
) -> None:
    store = app.state.store
    calls: list[str] = []
    original = store.aget_bytes

    async def counting(key: str) -> bytes:
        calls.append(key)
        data: bytes = await original(key)
        return data

    store.aget_bytes = counting
    url = f"{BASE}/compare?a=norris:12&b=max_verstappen:12"
    responses = await asyncio.gather(*[client.get(url) for _ in range(10)])
    assert {r.status_code for r in responses} == {200}
    assert len(calls) == 2  # one read per lap file


async def test_telemetry_disabled_without_storage(settings: Settings) -> None:
    # No S3 bucket: the cost-free production default (explicit, so a local .env can't leak in).
    application = create_app(settings.model_copy(update={"s3_bucket": ""}))
    async with (
        LifespanManager(application),
        AsyncClient(transport=ASGITransport(app=application), base_url="http://test") as c,
    ):
        r = await c.get(f"{BASE}/laps")
    assert r.status_code == 503
    assert r.headers["content-type"].startswith("application/problem+json")


async def test_cached_compare_skips_the_database(
    client: AsyncClient, seeded: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"{BASE}/compare?a=norris:12&b=max_verstappen:12"
    first = await client.get(url)

    async def no_db(*_: object, **__: object) -> None:
        raise AssertionError("cached compare must not query the database")

    monkeypatch.setattr(AsyncSession, "execute", no_db)
    again = await client.get(url)
    assert again.status_code == 200 and again.content == first.content


def circuit_parquet(seconds: float, phase: float) -> bytes:
    """A 5 km oval sampled like the feed: 4 positions a second, a tenth of a metre per unit."""
    straight, radius = 1700.0, 1600.0 / 2 / np.pi
    length = 2 * straight + 2 * np.pi * radius
    t = np.unique(np.concatenate(([0.0], np.arange(phase, seconds, 0.25), [seconds])))
    s = t / seconds * length
    turn = np.pi * radius
    a1 = (s - straight) / radius - np.pi / 2
    a2 = (s - 2 * straight - turn) / radius + np.pi / 2
    where = [s < straight, s < straight + turn, s < 2 * straight + turn]
    x = np.select(
        where,
        [s, straight + radius * np.cos(a1), 2 * straight + turn - s],
        radius * np.cos(a2),
    )
    y = np.select(
        where,
        [0 * s, radius + radius * np.sin(a1), 0 * s + 2 * radius],
        radius + radius * np.sin(a2),
    )
    n = len(t)
    lap = resample_lap(
        RawLap(
            t_s=t,
            speed_kph=np.full(n, length / seconds * 3.6),
            throttle_pct=np.full(n, 95.0),
            brake=np.zeros(n, dtype=bool),
            gear=np.full(n, 7, dtype=np.int64),
            rpm=np.full(n, 11000.0),
            x=x * 10,
            y=y * 10,
            lap_time_ms=int(seconds * 1000),
            z=50 * np.sin(s / length * 2 * np.pi),
        )
    )
    buf = io.BytesIO()
    columns = {c: getattr(lap, c) for c in (*COLUMNS, "z")}
    pq.write_table(pa.table(columns), buf, compression="zstd")
    return buf.getvalue()


@pytest.fixture
async def circuit_laps(app: FastAPI, pg_url: str, seeded: None) -> None:
    """Norris laps 20 to 23 of the race, on a real shape. They outpace the seeded round laps."""
    engine = make_engine(pg_url)
    async with make_session_factory(engine)() as s:
        sid = (
            await s.execute(
                text("select id from race_sessions where type = 'R' order by starts_at limit 1")
            )
        ).scalar_one()
        did = (await s.execute(text("select id from drivers where ref = 'norris'"))).scalar_one()
        await s.execute(text("delete from telemetry_index"))
        for i in range(4):
            seconds, lap = 70 + i * 0.2, 20 + i
            key = f"telemetry/2024/1/R/norris/{lap}.v2.parquet"
            app.state.store.put_bytes(key, circuit_parquet(seconds, 0.05 * i), "x")
            ms = int(seconds * 1000)
            s.add(
                TelemetryIndex(
                    race_session_id=sid,
                    driver_id=did,
                    lap_number=lap,
                    object_key=key,
                    points=500,
                    quality="good",
                    lap_time_ms=ms,
                )
            )
            s.add(
                LapRecord(
                    race_session_id=sid,
                    driver_id=did,
                    lap_number=lap,
                    lap_time_ms=ms,
                    s1_ms=ms // 4,
                    s2_ms=ms // 4,
                    s3_ms=ms // 2,
                )
            )
        await s.commit()
    await engine.dispose()


async def test_circuit_is_rebuilt_from_the_sessions_laps(
    client: AsyncClient, circuit_laps: None
) -> None:
    r = await client.get(f"{BASE}/circuit")
    assert r.status_code == 200
    body = r.json()
    assert body["length_m"] == pytest.approx(5000, rel=0.01)
    assert len(body["x"]) == len(body["y"]) == len(body["z"])
    assert min(body["z"]) == 0
    assert [c["direction"] for c in body["corners"]] == ["left", "left"]
    assert body["sectors_m"] == pytest.approx([1250, 2500], abs=20)
    assert body["laps_used"] == 4
    # Nobody has numbered this made-up circuit, so its corners are only counted.
    assert body["turns"] == [] and all(c["turns"] == [] for c in body["corners"])
    assert "immutable" not in r.headers["cache-control"]  # code that makes it can change
    assert "Origin" in r.headers["vary"]


async def test_path_places_a_lap_on_the_circuit(client: AsyncClient, circuit_laps: None) -> None:
    circuit = (await client.get(f"{BASE}/circuit")).json()
    r = await client.get(f"{BASE}/path", params={"driver": "norris", "lap": 21})
    assert r.status_code == 200
    body = r.json()
    assert body["progress_m"][0] == pytest.approx(0, abs=0.01)
    assert body["progress_m"][-1] == pytest.approx(circuit["length_m"], abs=0.2)
    assert body["time_s"][-1] == pytest.approx(70.2, abs=0.01)
    assert body["complete"] is True and body["start_ok"] is True


async def test_corners_compare_two_laps(client: AsyncClient, circuit_laps: None) -> None:
    r = await client.get(f"{BASE}/corners", params={"a": "norris:20", "b": "norris:23"})
    assert r.status_code == 200
    rows = r.json()["corners"]
    assert [c["numbers"] for c in rows] == [[1], [2]]
    assert sum(c["delta_s"] for c in rows) == pytest.approx(0.6, abs=0.01)
    assert any("NOR lap 20 gains" in n for c in rows for n in c["notes"])


async def test_circuit_needs_enough_laps(client: AsyncClient, seeded: None) -> None:
    for url in ("circuit", "path?driver=norris&lap=12", "corners?a=norris:12&b=max_verstappen:12"):
        r = await client.get(f"{BASE}/{url}")
        assert r.status_code == 404
        assert "at least 3 complete laps" in r.json()["detail"]


async def test_circuit_202_while_processing(client: AsyncClient, seeded: None) -> None:
    assert (await client.get(f"/v1/telemetry/{YEAR}/1/Q/circuit")).status_code == 202
    assert (await client.get(f"{BASE}/corners", params={"a": "x", "b": "y"})).status_code == 422
