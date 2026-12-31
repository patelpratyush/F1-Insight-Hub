import uuid
from datetime import date
from typing import Any

import pytest
from f1_db.models import Driver, Race, Season, SessionResult, Team
from f1_worker.jobs.entrants import drivers_by_number
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

Factory = async_sessionmaker[AsyncSession]


@pytest.fixture
async def world(session_factory: Factory) -> dict[str, uuid.UUID]:
    """Today Norris is 1, as Verstappen was in 2025. MSC is both Schumachers."""
    async with session_factory() as s, s.begin():
        await s.execute(text("truncate seasons, drivers, teams cascade"))
        old, new = Season(year=2025), Season(year=2026)

        def driver(ref: str, code: str, name: str, number: int | None = None) -> Driver:
            return Driver(ref=ref, code=code, given_name="A", family_name=name, number=number)

        people = {
            "max": driver("max", "VER", "Verstappen", 3),
            "lando": driver("lando", "NOR", "Norris", 1),
            "mick": driver("mick", "MSC", "Schumacher"),
            "michael": driver("michael", "MSC", "Schumacher"),
            "nico": driver("nico", "HÜL", "Hülkenberg"),
        }
        team = Team(ref="t", name="T")
        s.add_all([old, new, team, *people.values()])
        await s.flush()
        ids = {name: d.id for name, d in people.items()}
        for name, season in (("old", old), ("new", new)):
            race = Race(
                season_id=season.id,
                round=1,
                name="GP",
                circuit_name="C",
                race_date=date(season.year, 3, 5),
            )
            s.add(race)
            await s.flush()
            ids[name] = race.id
            s.add(
                SessionResult(
                    race_id=race.id,
                    session_type="R",
                    driver_id=ids["mick"],
                    team_id=team.id,
                    position=1,
                    points=25,
                    status="Finished",
                )
            )
        return ids


def entry(number: int, code: str, name: str) -> dict[str, Any]:
    return {"driver_number": number, "name_acronym": code, "last_name": name}


async def test_the_sessions_own_entry_list_decides(
    session_factory: Factory, world: dict[str, uuid.UUID]
) -> None:
    entries = [
        entry(1, "VER", "Verstappen"),
        entry(4, "NOR", "Norris"),
        entry(47, "MSC", "Schumacher"),
        entry(27, "HUL", "Hulkenberg"),
        entry(99, "XXX", "Nobody"),
    ]
    async with session_factory() as s:
        found = await drivers_by_number(s, world["old"], entries)
    assert found == {
        1: world["max"],
        4: world["lando"],
        47: world["mick"],  # the one who raced that day
        27: world["nico"],  # by name, whatever the accents
    }


async def test_todays_numbers_are_only_trusted_in_the_newest_season(
    session_factory: Factory, world: dict[str, uuid.UUID]
) -> None:
    async with session_factory() as s:
        assert await drivers_by_number(s, world["old"], []) == {}
        assert await drivers_by_number(s, world["new"], []) == {1: world["lando"], 3: world["max"]}
