"""Seed an open fantasy round (e2e and local dev only): 8 drivers, 4 teams, two races whose
qualifying is a week away, and round 1 prices. Idempotent; reruns push the sessions back into
the future. Do not run against production.

`--season` defaults to the current UTC year. The CI e2e job uses an earlier season (2024) so
the fixture season (2025) stays the latest one with races, which the browse pages rely on."""

import argparse
import asyncio
import os
from datetime import UTC, date, datetime, timedelta

from f1_core.ids import uuid7
from f1_db.models import FantasyPrice, Race, RaceSession
from f1_db.session import make_engine, make_session_factory
from f1_worker.jobs._upserts import upsert_driver, upsert_season, upsert_team
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

TEAMS = {"e2e_red": "Crimson", "e2e_blue": "Azure", "e2e_green": "Verde", "e2e_gold": "Aurum"}
# ref -> (given, family, team, price in tenths of a million): the 5 cheapest + 2 cheapest
# constructors fit the 100.0M budget; the 5 dearest do not.
DRIVERS = {
    "e2e_ava": ("Ava", "Apex", "e2e_red", 300),
    "e2e_bo": ("Bo", "Brake", "e2e_red", 250),
    "e2e_cy": ("Cy", "Curb", "e2e_blue", 200),
    "e2e_di": ("Di", "Draft", "e2e_blue", 150),
    "e2e_ed": ("Ed", "Esses", "e2e_green", 100),
    "e2e_fi": ("Fi", "Flag", "e2e_green", 90),
    "e2e_gus": ("Gus", "Grid", "e2e_gold", 80),
    "e2e_hal": ("Hal", "Hairpin", "e2e_gold", 60),
}
TEAM_PRICES = {"e2e_red": 280, "e2e_blue": 220, "e2e_green": 120, "e2e_gold": 90}


async def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", type=int, default=datetime.now(UTC).year)
    year = parser.parse_args(argv).season
    engine = make_engine(os.environ["DATABASE_URL"])
    try:
        async with make_session_factory(engine)() as s:
            season_id = await upsert_season(s, year)
            for ref, name in TEAMS.items():
                await upsert_team(s, ref, name, None)
            for ref, (given, family, _, _) in DRIVERS.items():
                await upsert_driver(s, ref, None, given, family, None, None)
            soon = datetime.now(UTC) + timedelta(days=7)
            for rnd in (1, 2):
                await s.execute(
                    insert(Race)
                    .values(
                        id=uuid7(),
                        season_id=season_id,
                        round=rnd,
                        name=f"E2E GP {rnd}",
                        circuit_name="E2E Ring",
                        race_date=date(year, 12, 1),
                    )
                    .on_conflict_do_nothing(index_elements=["season_id", "round"])
                )
                race_id = (
                    await s.execute(
                        select(Race.id).where(Race.season_id == season_id, Race.round == rnd)
                    )
                ).scalar_one()
                for typ, offset in (("Q", 0), ("R", 1)):
                    starts = soon + timedelta(days=7 * (rnd - 1) + offset)
                    await s.execute(
                        insert(RaceSession)
                        .values(
                            id=uuid7(),
                            race_id=race_id,
                            type=typ,
                            starts_at=starts,
                            status="scheduled",
                        )
                        .on_conflict_do_update(
                            index_elements=["race_id", "type"],
                            set_={"starts_at": starts, "status": "scheduled"},
                        )
                    )
            prices = [(r, "driver", p) for r, (_, _, _, p) in DRIVERS.items()]
            prices += [(r, "constructor", p) for r, p in TEAM_PRICES.items()]
            for ref, kind, price in prices:
                await s.execute(
                    insert(FantasyPrice)
                    .values(
                        id=uuid7(), season_id=season_id, round=1, ref=ref, kind=kind, price=price
                    )
                    .on_conflict_do_nothing(index_elements=["season_id", "round", "ref", "kind"])
                )
            await s.commit()
    finally:
        await engine.dispose()
    print(f"seeded fantasy round 1 for {year}")
    return len(DRIVERS)


if __name__ == "__main__":
    asyncio.run(main())
