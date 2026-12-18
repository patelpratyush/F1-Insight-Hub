"""Pre-season entry list: prices round 1 before any result of the season exists."""

from datetime import date
from decimal import Decimal

import pytest
from f1_db.models import (
    ConstructorStanding,
    Driver,
    DriverStanding,
    FantasyPrice,
    Race,
    Season,
    SessionResult,
    Team,
)
from f1_worker.jobs.entry_list import ingest_entry_list
from f1_worker.sources.jolpica import EntryDriver, EntryList, EntryTeam, JolpicaClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

Factory = async_sessionmaker[AsyncSession]
YEAR = 2093
DRIVERS = [f"d{i:02}" for i in range(22)]
TEAMS = [f"t{i:02}" for i in range(11)]


class StubClient(JolpicaClient):
    def __init__(self, drivers: list[str], teams: list[str]) -> None:
        self.entry = EntryList(
            [EntryDriver(r, None, "G", r, None, None) for r in drivers],
            [EntryTeam(r, r.upper(), None) for r in teams],
        )

    async def entry_list(self, year: int) -> EntryList:
        return self.entry


@pytest.fixture
async def new_season(session_factory: Factory) -> None:
    """Last season's final standings for all but the last driver and team; no results this year."""
    async with session_factory() as s:
        await s.execute(text("truncate seasons, drivers, teams cascade"))
        prev, season = Season(year=YEAR - 1), Season(year=YEAR)
        teams = {r: Team(ref=r, name=r.upper()) for r in TEAMS[:-1]}
        drivers = {r: Driver(ref=r, given_name="G", family_name=r) for r in DRIVERS[:-1]}
        retired = Driver(ref="retired", given_name="Old", family_name="Timer")
        s.add_all([prev, season, retired, *teams.values(), *drivers.values()])
        await s.flush()
        s.add(
            Race(
                season_id=season.id,
                round=1,
                name="GP",
                circuit_name="C",
                race_date=date(YEAR, 3, 1),
            )
        )
        for i, d in enumerate([retired, *drivers.values()]):
            s.add(
                DriverStanding(
                    season_id=prev.id,
                    round=22,
                    driver_id=d.id,
                    team_id=teams[TEAMS[0]].id,
                    position=i + 1,
                    points=Decimal(500 - 10 * i),
                    wins=0,
                )
            )
        for i, t in enumerate(teams.values()):
            s.add(
                ConstructorStanding(
                    season_id=prev.id,
                    round=22,
                    team_id=t.id,
                    position=i + 1,
                    points=Decimal(500 - 10 * i),
                    wins=0,
                )
            )
        await s.commit()


async def prices(f: Factory) -> dict[str, int]:
    async with f() as s:
        rows = await s.execute(select(FantasyPrice.ref, FantasyPrice.price))
        return {r: p for r, p in rows}


async def test_prices_round_one_from_the_entry_list(
    session_factory: Factory, new_season: None
) -> None:
    assert await ingest_entry_list(session_factory, StubClient(DRIVERS, TEAMS), YEAR) == 33
    got = await prices(session_factory)
    assert set(got) == {*DRIVERS, *TEAMS}  # the retired driver is not in the field
    assert got["d00"] == 300 and got["d20"] == 50
    assert 50 < got["d21"] < 300 and 80 < got["t10"] < 300  # rookie and new team: median
    async with session_factory() as s:
        rookie = (await s.execute(select(Driver).where(Driver.ref == "d21"))).scalar_one()
    assert rookie.family_name == "d21"


async def test_waits_for_a_full_field(session_factory: Factory, new_season: None) -> None:
    assert await ingest_entry_list(session_factory, StubClient([], []), YEAR) == 0
    assert await ingest_entry_list(session_factory, StubClient(DRIVERS[:8], TEAMS), YEAR) == 0
    assert await prices(session_factory) == {}


async def test_late_entries_are_added_without_moving_published_prices(
    session_factory: Factory, new_season: None
) -> None:
    await ingest_entry_list(session_factory, StubClient(DRIVERS[:-1], TEAMS), YEAR)
    before = await prices(session_factory)
    assert await ingest_entry_list(session_factory, StubClient(DRIVERS, TEAMS), YEAR) == 1
    after = await prices(session_factory)
    assert {r: p for r, p in after.items() if r in before} == before and "d21" in after


async def test_does_nothing_once_the_season_has_results(
    session_factory: Factory, new_season: None
) -> None:
    async with session_factory() as s:
        race = (await s.execute(select(Race.id))).scalar_one()
        driver = (await s.execute(select(Driver.id).where(Driver.ref == "d00"))).scalar_one()
        team = (await s.execute(select(Team.id).where(Team.ref == "t00"))).scalar_one()
        s.add(
            SessionResult(
                race_id=race, driver_id=driver, team_id=team, session_type="Q", position=1
            )
        )
        await s.commit()
    # Jolpica's list then also holds practice-only drivers.
    assert await ingest_entry_list(session_factory, StubClient(DRIVERS, TEAMS), YEAR) == 0
    assert await prices(session_factory) == {}
