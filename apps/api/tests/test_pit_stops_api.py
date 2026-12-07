import pytest
from f1_db.models import Driver, LapRecord, PitStop, Race, RaceSession, Season, Stint
from f1_db.session import make_engine, make_session_factory
from httpx import AsyncClient
from seed import YEAR, SeedIds, seed_season
from sqlalchemy import select

URL = f"/v1/races/{YEAR}/1/strategy"


@pytest.fixture
async def seeded(pg_url: str) -> SeedIds:
    """Season 1997 seed plus a wet-to-dry 58-lap round 1: steady never stops."""
    ids = await seed_season(pg_url)
    engine = make_engine(pg_url)
    async with make_session_factory(engine)() as s:
        sid = (
            await s.execute(
                select(RaceSession.id)
                .join(Race, Race.id == RaceSession.race_id)
                .join(Season, Season.id == Race.season_id)
                .where(Season.year == YEAR, Race.round == 1, RaceSession.type == "R")
            )
        ).scalar_one()
        d = {x.ref: x.id for x in (await s.execute(select(Driver))).scalars()}

        def stint(ref: str, n: int, compound: str, start: int, end: int | None) -> Stint:
            return Stint(
                race_session_id=sid,
                driver_id=d[ref],
                stint_number=n,
                compound=compound,
                lap_start=start,
                lap_end=end,
            )

        s.add_all(
            [
                stint("steady", 1, "INTERMEDIATE", 1, None),
                stint("swapper", 1, "INTERMEDIATE", 1, 20),
                stint("swapper", 2, "MEDIUM", 21, 40),
                stint("swapper", 3, "UNKNOWN", 41, None),
                stint("dnfer", 1, "WET", 1, 12),
                PitStop(
                    race_session_id=sid, driver_id=d["swapper"], lap_number=20, duration_ms=24100
                ),
                PitStop(
                    race_session_id=sid, driver_id=d["swapper"], lap_number=40, duration_ms=None
                ),
                LapRecord(race_session_id=sid, driver_id=d["steady"], lap_number=58),
            ]
        )
        await s.commit()
    await engine.dispose()
    return ids


async def test_unknown_race_is_404_problem(client: AsyncClient, seeded: SeedIds) -> None:
    r = await client.get(f"/v1/races/{YEAR}/99/strategy")
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/problem+json")


async def test_driver_with_zero_stops_and_open_stint_extends_to_total_laps(
    client: AsyncClient, seeded: SeedIds
) -> None:
    r = await client.get(URL)
    assert r.status_code == 200 and "max-age=60" in r.headers["cache-control"]
    body = r.json()
    assert body["total_laps"] == 58
    # Ordered by race classification, unclassified last.
    assert [x["driver"]["ref"] for x in body["drivers"]] == ["steady", "swapper", "dnfer"]
    steady = body["drivers"][0]
    assert steady["pit_stops"] == []
    assert steady["stints"] == [
        {"n": 1, "compound": "INTERMEDIATE", "lap_start": 1, "lap_end": 58, "laps": 58}
    ]


async def test_wet_race_intermediate_to_slick_changes(client: AsyncClient, seeded: SeedIds) -> None:
    swapper = (await client.get(URL)).json()["drivers"][1]
    assert [
        (x["compound"], x["lap_start"], x["lap_end"], x["laps"]) for x in swapper["stints"]
    ] == [
        ("INTERMEDIATE", 1, 20, 20),
        ("MEDIUM", 21, 40, 20),
        ("UNKNOWN", 41, 58, 18),
    ]
    assert swapper["pit_stops"] == [
        {"lap": 20, "duration_ms": 24100},
        {"lap": 40, "duration_ms": None},
    ]


async def test_race_without_strategy_data(client: AsyncClient, seeded: SeedIds) -> None:
    body = (await client.get(f"/v1/races/{YEAR}/3/strategy")).json()
    assert body == {"drivers": [], "total_laps": 0}
