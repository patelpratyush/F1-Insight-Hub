import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime
from typing import Any

import pytest
from f1_core.race_sim import MODEL_VERSION, replay_run
from f1_db.models import PredictionRun, RaceSession, WeatherSample
from f1_worker.jobs.predictions import create_prediction_run, next_race_id, predict_race
from f1_worker.jobs.ratings import rebuild_ratings
from sqlalchemy import update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

Seed = Callable[[dict[tuple[int, int], Any]], Awaitable[dict[tuple[int, int], uuid.UUID]]]

FIELD = [("a", "x"), ("b", "x"), ("c", "y"), ("d", "y")]


def finished(order: list[tuple[str, str]]) -> dict[str, Any]:
    return {
        "R": [(d, t, i + 1, "Finished") for i, (d, t) in enumerate(order)],
        "Q": [(d, t, i + 1, "") for i, (d, t) in enumerate(order)],
    }


SPEC: dict[tuple[int, int], Any] = {
    (2024, 1): finished(FIELD),
    (2024, 2): finished(FIELD),
    (2024, 3): finished(FIELD),
    # qualifying done, race not yet run: d took pole
    (2025, 1): {"Q": [("d", "y", 1, ""), ("c", "y", 2, ""), ("a", "x", 3, ""), ("b", "x", 4, "")]},
    (2025, 2): {},  # nothing yet
}


@pytest.fixture
async def races(
    seed_races: Seed, session_factory: async_sessionmaker[AsyncSession]
) -> dict[tuple[int, int], uuid.UUID]:
    ids = await seed_races(SPEC)
    await rebuild_ratings(session_factory, 2025, from_season=2024)
    return ids


async def load(factory: async_sessionmaker[AsyncSession], run_id: uuid.UUID) -> PredictionRun:
    async with factory() as s:
        run = await s.get(PredictionRun, run_id)
        assert run is not None
        return run


async def test_run_replays_exactly_and_uses_the_qualifying_grid(
    session_factory: async_sessionmaker[AsyncSession], races: dict[tuple[int, int], uuid.UUID]
) -> None:
    run_id = await create_prediction_run(session_factory, races[(2025, 1)], seed=123, n=2000)
    run = await load(session_factory, run_id)
    assert run.model_version == MODEL_VERSION and run.seed == 123
    assert replay_run(run.inputs_json) == run.output_json
    assert run.inputs_json["grid_source"] == "official"
    assert run.inputs_json["grid"] == {"d": 1, "c": 2, "a": 3, "b": 4}
    assert run.inputs_json["teams"] == {"a": "x", "b": "x", "c": "y", "d": "y"}
    assert run.inputs_json["ratings"]["drivers"]["a"]["races"] > 0
    drivers = run.output_json["drivers"]
    assert sum(d["win_prob"] for d in drivers) == pytest.approx(1.0, abs=1e-6)


async def test_missing_qualifying_gives_predicted_grid_from_ratings(
    session_factory: async_sessionmaker[AsyncSession], races: dict[tuple[int, int], uuid.UUID]
) -> None:
    run = await load(
        session_factory, await create_prediction_run(session_factory, races[(2025, 2)])
    )
    assert run.inputs_json["grid_source"] == "predicted"
    # entry list = the last race with results (2024 R3); strongest (a, team x) starts first
    assert run.inputs_json["grid"]["a"] == 1
    assert sorted(run.inputs_json["grid"].values()) == [1, 2, 3, 4]
    assert 0 <= run.seed < 2**31
    assert replay_run(run.inputs_json) == run.output_json


async def test_rain_probability_from_weather_rows_is_fractional(
    session_factory: async_sessionmaker[AsyncSession], races: dict[tuple[int, int], uuid.UUID]
) -> None:
    race_id = races[(2025, 1)]
    start = datetime(2025, 3, 15, 14, tzinfo=UTC)
    async with session_factory() as s:
        s.add(RaceSession(race_id=race_id, type="R", starts_at=start))
        s.add_all(
            [
                WeatherSample(
                    race_id=race_id, observed_at=start, rain_probability=35.0, source="t"
                ),
                WeatherSample(
                    race_id=race_id,
                    observed_at=datetime(2025, 3, 14, 14, tzinfo=UTC),
                    rain_probability=90.0,
                    source="t",
                ),
                WeatherSample(
                    race_id=race_id,
                    observed_at=datetime(2025, 3, 15, 14, 30, tzinfo=UTC),
                    rain_probability=None,
                    source="t",
                ),
            ]
        )
        await s.commit()
    run = await load(session_factory, await create_prediction_run(session_factory, race_id, n=500))
    assert run.inputs_json["rain_probability"] == pytest.approx(0.35)
    dry = await load(
        session_factory, await create_prediction_run(session_factory, races[(2025, 2)], n=500)
    )
    assert dry.inputs_json["rain_probability"] == 0.0


async def test_run_row_cannot_be_updated(
    session_factory: async_sessionmaker[AsyncSession], races: dict[tuple[int, int], uuid.UUID]
) -> None:
    run_id = await create_prediction_run(session_factory, races[(2025, 1)], n=200)
    async with session_factory() as s:
        with pytest.raises(DBAPIError, match="immutable"):
            await s.execute(update(PredictionRun).where(PredictionRun.id == run_id).values(seed=1))


async def test_no_entry_list_is_an_error(
    seed_races: Seed, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    ids = await seed_races({(2025, 1): {}})
    with pytest.raises(ValueError, match="entry list"):
        await create_prediction_run(session_factory, ids[(2025, 1)])


class EmptyJolpica:
    """Qualifying is not published yet."""

    async def results(self, year: int, rnd: int) -> list[Any]:
        return []

    async def qualifying(self, year: int, rnd: int) -> list[Any]:
        return []

    async def sprint(self, year: int, rnd: int) -> list[Any]:
        return []


async def test_predict_race_refreshes_and_creates_a_run(
    session_factory: async_sessionmaker[AsyncSession], races: dict[tuple[int, int], uuid.UUID]
) -> None:
    run_id = await predict_race(session_factory, EmptyJolpica(), races[(2025, 1)])  # type: ignore[arg-type]
    run = await load(session_factory, run_id)
    assert run.race_id == races[(2025, 1)]


async def test_next_race_is_the_first_on_or_after_today(
    session_factory: async_sessionmaker[AsyncSession], races: dict[tuple[int, int], uuid.UUID]
) -> None:
    # seeded race dates: 1 March + 14 days x round
    assert await next_race_id(session_factory, date(2025, 3, 15)) == races[(2025, 1)]
    assert await next_race_id(session_factory, date(2025, 3, 16)) == races[(2025, 2)]
    assert await next_race_id(session_factory, date(2026, 1, 1)) is None
