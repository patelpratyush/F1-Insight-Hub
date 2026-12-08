import os
import subprocess
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from datetime import date, timedelta
from pathlib import Path

import pytest
from f1_db.models import Driver, Race, Season, SessionResult, Team
from f1_db.session import make_engine, make_session_factory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from testcontainers.postgres import PostgresContainer

DB_DIR = Path(__file__).resolve().parents[3] / "packages" / "db-py"


@pytest.fixture(scope="session")
def pg_url() -> Iterator[str]:
    with PostgresContainer("postgres:16-alpine", driver="asyncpg") as pg:
        url = pg.get_connection_url()
        subprocess.run(
            ["alembic", "upgrade", "head"],  # noqa: S607
            cwd=DB_DIR,
            check=True,
            env={**os.environ, "DATABASE_URL": url},
        )
        yield url


@pytest.fixture
async def session_factory(pg_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = make_engine(pg_url)
    yield make_session_factory(engine)
    await engine.dispose()


# (driver_ref, team_ref, position or None, status)
Finish = tuple[str, str, int | None, str]
RaceSpec = dict[str, list[Finish]]  # session type (R, Q) -> rows; empty dict = race not run yet
SeedRaces = Callable[[dict[tuple[int, int], RaceSpec]], Awaitable[dict[tuple[int, int], uuid.UUID]]]


@pytest.fixture
def seed_races(session_factory: async_sessionmaker[AsyncSession]) -> SeedRaces:
    """Truncate results tables, then create seasons, races and results from a spec keyed by
    (year, round). Returns race ids by (year, round)."""

    async def seed(spec: dict[tuple[int, int], RaceSpec]) -> dict[tuple[int, int], uuid.UUID]:
        async with session_factory() as s:
            await s.execute(
                text(
                    "truncate session_results, rating_snapshots, prediction_runs, weather_samples,"
                    " race_sessions, races, circuits, driver_team_stints, drivers, teams,"
                    " seasons cascade"
                )
            )
            seasons: dict[int, uuid.UUID] = {}
            drivers: dict[str, uuid.UUID] = {}
            teams: dict[str, uuid.UUID] = {}
            ids: dict[tuple[int, int], uuid.UUID] = {}
            for (year, rnd), sessions in sorted(spec.items()):
                if year not in seasons:
                    season = Season(year=year)
                    s.add(season)
                    await s.flush()
                    seasons[year] = season.id
                race = Race(
                    season_id=seasons[year],
                    round=rnd,
                    name=f"GP {rnd}",
                    circuit_name="C",
                    race_date=date(year, 3, 1) + timedelta(days=14 * rnd),
                )
                s.add(race)
                await s.flush()
                ids[(year, rnd)] = race.id
                for session_type, rows in sessions.items():
                    for driver_ref, team_ref, position, status in rows:
                        if team_ref not in teams:
                            team = Team(ref=team_ref, name=team_ref)
                            s.add(team)
                            await s.flush()
                            teams[team_ref] = team.id
                        if driver_ref not in drivers:
                            driver = Driver(ref=driver_ref, given_name="G", family_name=driver_ref)
                            s.add(driver)
                            await s.flush()
                            drivers[driver_ref] = driver.id
                        s.add(
                            SessionResult(
                                race_id=race.id,
                                session_type=session_type,
                                driver_id=drivers[driver_ref],
                                team_id=teams[team_ref],
                                position=position,
                                grid=position if session_type == "R" else None,
                                status=status,
                            )
                        )
            await s.commit()
            return ids

    return seed


@pytest.fixture(scope="session")
def redis_url() -> Iterator[str]:
    from testcontainers.redis import RedisContainer

    with RedisContainer("redis:7-alpine") as r:
        yield f"redis://{r.get_container_host_ip()}:{r.get_exposed_port(6379)}/0"
