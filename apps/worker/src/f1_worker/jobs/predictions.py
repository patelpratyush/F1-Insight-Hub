"""Immutable, reproducible prediction runs for a race."""

import secrets
import uuid
from datetime import UTC, date, datetime, time

from f1_core.race_sim import (
    DEFAULT_SAFETY_CAR_RATE,
    MODEL_VERSION,
    GridSource,
    RaceContext,
    replay_run,
    run_inputs,
)
from f1_core.ratings import win_strength
from f1_core.tracks import track_profile
from f1_db.models import (
    Circuit,
    Driver,
    PredictionRun,
    Race,
    RaceSession,
    Season,
    SessionResult,
    Team,
    WeatherSample,
)
from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from f1_worker.jobs.ratings import latest_ratings, rebuild_ratings
from f1_worker.jobs.results import ingest_results
from f1_worker.sources.jolpica import JolpicaClient

DEFAULT_SIMS = 10_000


async def create_prediction_run(
    session_factory: async_sessionmaker[AsyncSession],
    race_id: uuid.UUID,
    *,
    seed: int | None = None,
    n: int = DEFAULT_SIMS,
) -> uuid.UUID:
    """Grid from qualifying ("official"), else the latest entry list ordered by rating
    ("predicted"); ratings from before this round; rain from the forecast nearest the start."""
    async with session_factory() as s:
        race, year, circuit_ref = (
            await s.execute(
                select(Race, Season.year, Circuit.ref)
                .join(Season, Season.id == Race.season_id)
                .outerjoin(Circuit, Circuit.id == Race.circuit_id)
                .where(Race.id == race_id)
            )
        ).one()
        ratings = await latest_ratings(s, year, race.round, MODEL_VERSION)

        quali = await _results(s, race.id, ("Q",))
        grid_source: GridSource = "official" if quali else "predicted"
        if quali:
            entries = sorted(quali, key=lambda e: (e[2] is None, e[2] or 0, e[0]))
            teams = {d: t for d, t, _ in entries}
            grid = {d: i + 1 for i, (d, _, _) in enumerate(entries)}
        else:
            teams = await _entry_list(s, year, race.round)
            if not teams:
                raise ValueError(f"no entry list for race {race_id}")
            by_strength = sorted(teams, key=lambda d: (-win_strength(ratings, d, teams[d])[0], d))
            grid = {d: i + 1 for i, d in enumerate(by_strength)}

        ctx = RaceContext(
            grid=grid,
            teams=teams,
            ratings=ratings,
            rain_probability=await _rain_probability(s, race),
            track=track_profile(circuit_ref),
            safety_car_rate=DEFAULT_SAFETY_CAR_RATE,
            grid_source=grid_source,
        )
        run_seed = secrets.randbelow(2**31) if seed is None else seed
        inputs = run_inputs(ctx, n=n, seed=run_seed, grid_source=grid_source)
        run = PredictionRun(
            race_id=race.id,
            model_version=MODEL_VERSION,
            seed=run_seed,
            inputs_json=inputs,
            output_json=replay_run(inputs),
        )
        s.add(run)
        await s.commit()
        return run.id


async def _results(
    s: AsyncSession, race_id: uuid.UUID, types: tuple[str, ...]
) -> list[tuple[str, str, int | None]]:
    rows = await s.execute(
        select(Driver.ref, Team.ref, SessionResult.position)
        .join(Driver, Driver.id == SessionResult.driver_id)
        .join(Team, Team.id == SessionResult.team_id)
        .where(SessionResult.race_id == race_id, SessionResult.session_type.in_(types))
    )
    return [(d, t, p) for d, t, p in rows.all()]


async def _entry_list(s: AsyncSession, year: int, rnd: int) -> dict[str, str]:
    """driver -> team from the latest earlier race with race or qualifying results.
    shortcut: round 1 of a season uses last season's field; new teams appear after qualifying."""
    latest = (
        await s.execute(
            select(Race.id)
            .join(Season, Season.id == Race.season_id)
            .join(SessionResult, SessionResult.race_id == Race.id)
            .where(
                tuple_(Season.year, Race.round) < tuple_(year, rnd),
                SessionResult.session_type.in_(("R", "Q")),
            )
            .order_by(Season.year.desc(), Race.round.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if latest is None:
        return {}
    rows = await _results(s, latest, ("R",)) or await _results(s, latest, ("Q",))
    return {d: t for d, t, _ in rows}


async def _rain_probability(s: AsyncSession, race: Race) -> float:
    """Open-Meteo stores percent; the model wants 0..1. No forecast = dry."""
    start = (
        await s.execute(
            select(RaceSession.starts_at).where(
                RaceSession.race_id == race.id, RaceSession.type == "R"
            )
        )
    ).scalar_one_or_none() or datetime.combine(race.race_date, time(13), tzinfo=UTC)
    rows = await s.execute(
        select(WeatherSample.observed_at, WeatherSample.rain_probability).where(
            WeatherSample.race_id == race.id
        )
    )
    samples = [(at, pct) for at, pct in rows.all() if pct is not None]
    if not samples:
        return 0.0
    _, pct = min(samples, key=lambda row: abs(row[0] - start))
    return min(1.0, max(0.0, pct / 100))


async def predict_race(
    session_factory: async_sessionmaker[AsyncSession], jolpica: JolpicaClient, race_id: uuid.UUID
) -> uuid.UUID:
    """Pull the latest qualifying (if published), rebuild ratings, then create a run."""
    async with session_factory() as s:
        year, rnd = (
            await s.execute(
                select(Season.year, Race.round)
                .join(Season, Season.id == Race.season_id)
                .where(Race.id == race_id)
            )
        ).one()
    await ingest_results(session_factory, jolpica, year, rnd)
    await rebuild_ratings(session_factory, year)
    return await create_prediction_run(session_factory, race_id)


async def next_race_id(
    session_factory: async_sessionmaker[AsyncSession], today: date
) -> uuid.UUID | None:
    async with session_factory() as s:
        return (
            await s.execute(
                select(Race.id).where(Race.race_date >= today).order_by(Race.race_date).limit(1)
            )
        ).scalar_one_or_none()
