"""Ingest Jolpica's season entry list so fantasy round 1 is priced before any result exists."""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from f1_worker.jobs._upserts import upsert_driver, upsert_team
from f1_worker.jobs.fantasy_pricing import seed_initial_prices
from f1_worker.runs import record_run
from f1_worker.sources.jolpica import JolpicaClient

# Prices are ranked within the field and never rewritten, so wait for a (nearly) full grid.
MIN_DRIVERS = 20
MIN_TEAMS = 10


async def ingest_entry_list(
    session_factory: async_sessionmaker[AsyncSession], client: JolpicaClient, year: int
) -> int:
    """Returns the number of round 1 prices written; 0 until the list is out, and again once
    the season has results."""
    entry = await client.entry_list(year)
    if len(entry.drivers) < MIN_DRIVERS or len(entry.teams) < MIN_TEAMS:
        return 0
    async with record_run(session_factory, "entry_list") as run:
        async with session_factory() as s:
            for d in entry.drivers:
                await upsert_driver(
                    s, d.ref, d.code, d.given_name, d.family_name, d.number, d.nationality
                )
            for t in entry.teams:
                await upsert_team(s, t.ref, t.name, t.nationality)
            await s.commit()
        run.rows = await seed_initial_prices(
            session_factory, year, ([d.ref for d in entry.drivers], [t.ref for t in entry.teams])
        )
        return run.rows
