import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from f1_core.race_sim import MODEL_VERSION
from f1_core.ratings import (
    Entry,
    RaceOutcome,
    RatingParams,
    Ratings,
    new_season_prior,
    qualifying_update,
    ratings_from_json,
    update_ratings,
)
from f1_db.models import RatingSnapshot, Season
from f1_worker.jobs.ratings import latest_ratings, rebuild_ratings
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

Seed = Callable[[dict[tuple[int, int], Any]], Awaitable[dict[tuple[int, int], uuid.UUID]]]

ORDER = [("a", "x"), ("b", "x"), ("c", "y"), ("d", "y")]


def race(order: list[tuple[str, str]], dnf: str | None = None) -> dict[str, Any]:
    """Race finishing in `order`; `dnf` retires with an engine failure (unclassified)."""
    rows = [
        (d, t, None if d == dnf else i + 1, "Engine" if d == dnf else "Finished")
        for i, (d, t) in enumerate(order)
    ]
    quali = [(d, t, i + 1, "") for i, (d, t) in enumerate(reversed(order))]
    return {"R": rows, "Q": quali}


SPEC: dict[tuple[int, int], Any] = {
    (2020, 1): race(ORDER),
    (2020, 2): race(ORDER[::-1], dnf="a"),
    (2021, 1): race(ORDER),
    (2021, 2): race(ORDER),
    (2021, 3): {},  # cancelled / not yet run
    (2021, 4): race(ORDER[::-1]),
}


@pytest.fixture
async def seeded(seed_races: Seed) -> dict[tuple[int, int], uuid.UUID]:
    return await seed_races(SPEC)


async def snapshots(
    factory: async_sessionmaker[AsyncSession],
) -> dict[tuple[int, int], dict[str, Any]]:
    async with factory() as s:
        rows = await s.execute(
            select(Season.year, RatingSnapshot.after_round, RatingSnapshot.ratings_json)
            .join(Season, Season.id == RatingSnapshot.season_id)
            .where(RatingSnapshot.model_version == MODEL_VERSION)
        )
        return {(y, r): j for y, r, j in rows.all()}


async def test_rebuild_writes_one_snapshot_per_race_and_is_idempotent(
    session_factory: async_sessionmaker[AsyncSession], seeded: object
) -> None:
    assert await rebuild_ratings(session_factory, 2021, from_season=2020) == 5
    first = await snapshots(session_factory)
    assert await rebuild_ratings(session_factory, 2021, from_season=2020) == 5
    assert await snapshots(session_factory) == first
    assert set(first) == {(2020, 1), (2020, 2), (2021, 1), (2021, 2), (2021, 4)}


async def test_first_season_starts_from_neutral_priors_and_json_round_trips(
    session_factory: async_sessionmaker[AsyncSession], seeded: object
) -> None:
    await rebuild_ratings(session_factory, 2021, from_season=2020)
    snap = ratings_from_json((await snapshots(session_factory))[(2020, 1)])
    entries = [Entry(d, t, i + 1, i + 1, None) for i, (d, t) in enumerate(ORDER)]
    quali = [Entry(d, t, i + 1, None, None) for i, (d, t) in enumerate(ORDER[::-1])]
    expected = update_ratings(
        qualifying_update(Ratings({}, {}), RaceOutcome(2020, 1, quali)),
        RaceOutcome(2020, 1, entries),
    )
    assert snap == expected


async def test_mechanical_dnf_from_status_spares_the_driver(
    session_factory: async_sessionmaker[AsyncSession], seeded: object
) -> None:
    await rebuild_ratings(session_factory, 2021, from_season=2020)
    snaps = await snapshots(session_factory)
    before = ratings_from_json(snaps[(2020, 1)])
    after = ratings_from_json(snaps[(2020, 2)])
    # "a" retired (Engine): only qualifying (where a was last) moved a's driver rating
    assert after.drivers["a"].races == before.drivers["a"].races + 1


async def test_skipped_round_does_not_break_chain(
    session_factory: async_sessionmaker[AsyncSession], seeded: object
) -> None:
    await rebuild_ratings(session_factory, 2021, from_season=2020)
    snaps = await snapshots(session_factory)
    async with session_factory() as s:
        for before_round in (3, 4):
            got = await latest_ratings(s, 2021, before_round, MODEL_VERSION)
            assert got == ratings_from_json(snaps[(2021, 2)])
        after_4 = await latest_ratings(s, 2021, 5, MODEL_VERSION)
    assert after_4 == ratings_from_json(snaps[(2021, 4)])


async def test_round_one_uses_prior_season_with_inflated_sigma(
    session_factory: async_sessionmaker[AsyncSession], seeded: object
) -> None:
    await rebuild_ratings(session_factory, 2021, from_season=2020)
    snaps = await snapshots(session_factory)
    end_2020 = ratings_from_json(snaps[(2020, 2)])
    async with session_factory() as s:
        got = await latest_ratings(s, 2021, 1, MODEL_VERSION)
        unknown_version = await latest_ratings(s, 2021, 1, "0.0.0-none")
        next_season = await latest_ratings(s, 2022, 1, MODEL_VERSION)
    assert got == new_season_prior(end_2020, RatingParams(), 2021)
    assert got.drivers["b"].sigma > end_2020.drivers["b"].sigma
    assert unknown_version == Ratings({}, {})
    assert next_season == new_season_prior(
        ratings_from_json(snaps[(2021, 4)]), RatingParams(), 2022
    )
