import uuid
from datetime import UTC, datetime

import pytest
from f1_core.race_sim import NEUTRAL_TRACK, RaceContext, replay_run, run_inputs
from f1_core.ratings import Rating, Ratings
from f1_db.models import PredictionRun, Race, Season
from f1_db.session import make_engine, make_session_factory
from httpx import AsyncClient
from seed import YEAR, seed_season
from sqlalchemy import select


def ctx(grid: dict[str, int]) -> RaceContext:
    return RaceContext(
        grid=grid,
        teams={"steady": "alpha", "swapper": "beta", "dnfer": "beta"},
        ratings=Ratings(
            drivers={"steady": Rating(0.5, 0.3, 20), "swapper": Rating(0.2, 0.3, 20)},
            teams={"alpha": Rating(0.3, 0.3, 20), "beta": Rating(0.0, 0.3, 20)},
        ),
        rain_probability=0.2,
        track=NEUTRAL_TRACK,
        safety_car_rate=0.5,
    )


@pytest.fixture
async def runs(pg_url: str) -> dict[str, uuid.UUID]:
    """Two runs for round 3: an early predicted-grid run, then one after qualifying."""
    await seed_season(pg_url)
    engine = make_engine(pg_url)
    async with make_session_factory(engine)() as s:
        race_id = (
            await s.execute(
                select(Race.id)
                .join(Season, Season.id == Race.season_id)
                .where(Season.year == YEAR, Race.round == 3)
            )
        ).scalar_one()
        made: dict[str, uuid.UUID] = {}
        for name, grid, source, day in (
            ("early", {"steady": 1, "swapper": 2, "dnfer": 3}, "predicted", 11),
            ("late", {"swapper": 1, "steady": 2, "dnfer": 3}, "official", 15),
        ):
            inputs = run_inputs(ctx(grid), n=1000, seed=day, grid_source=source)  # type: ignore[arg-type]
            run = PredictionRun(
                race_id=race_id,
                model_version="1.0.0",
                seed=day,
                inputs_json=inputs,
                output_json=replay_run(inputs),
                created_at=datetime(YEAR, 3, day, tzinfo=UTC),
            )
            s.add(run)
            await s.flush()
            made[name] = run.id
        await s.commit()
    await engine.dispose()
    return made


async def test_latest_run_with_probabilities_summing_to_one(
    client: AsyncClient, runs: dict[str, uuid.UUID]
) -> None:
    r = await client.get(f"/v1/predictions/{YEAR}/3")
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == str(runs["late"])
    assert (body["season"], body["round"]) == (YEAR, 3)
    assert body["model_version"] == "1.0.0" and body["grid_source"] == "official"
    assert body["created_at"].startswith(f"{YEAR}-03-15")
    drivers = body["drivers"]
    assert [d["driver"]["ref"] for d in drivers] == ["swapper", "steady", "dnfer"]
    assert [d["grid"] for d in drivers] == [1, 2, 3]
    assert drivers[0]["team_ref"] == "beta" and drivers[0]["driver"]["family_name"] == "Swap"
    assert abs(sum(d["win_prob"] for d in drivers) - 1.0) < 1e-6
    lo, hi = drivers[0]["position_ci95"]
    assert 1 <= lo <= hi <= 3


async def test_history_newest_first_and_run_by_id(
    client: AsyncClient, runs: dict[str, uuid.UUID]
) -> None:
    history = (await client.get(f"/v1/predictions/{YEAR}/3/history")).json()
    assert [h["id"] for h in history] == [str(runs["late"]), str(runs["early"])]
    assert history[1]["grid_source"] == "predicted"
    r = await client.get(f"/v1/predictions/runs/{runs['early']}")
    assert r.status_code == 200
    assert r.json()["grid_source"] == "predicted"
    assert "immutable" in r.headers["cache-control"]


async def test_missing_run_is_a_404_problem(
    client: AsyncClient, runs: dict[str, uuid.UUID]
) -> None:
    for url in (
        f"/v1/predictions/{YEAR}/1",
        f"/v1/predictions/{YEAR}/30",
        f"/v1/predictions/runs/{uuid.uuid4()}",
    ):
        r = await client.get(url)
        assert r.status_code == 404, url
        assert r.headers["content-type"] == "application/problem+json"
    assert (await client.get(f"/v1/predictions/{YEAR}/1/history")).json() == []
