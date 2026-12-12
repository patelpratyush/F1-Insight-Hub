"""Mock fantasy race weekend: seeds a fake season (2090) with 8 drivers, 4 constructors, a
sprint weekend's qualifying, sprint and race results, three users' teams and a league, then
runs the real lock-snapshot and scoring jobs and prints the leaderboard. Totals are checked
by hand in tests/test_mock_weekend.py. Idempotent; use on local or test databases only."""

import asyncio
import os
import uuid
from datetime import UTC, date, datetime, timedelta

from f1_core.fantasy.leaderboard import TeamTotals, rank
from f1_db.models import (
    Driver,
    FantasyPick,
    FantasyScore,
    FantasyTeam,
    LapRecord,
    League,
    LeagueMember,
    Race,
    RaceSession,
    Season,
    SessionResult,
    Team,
)
from f1_db.session import make_engine, make_session_factory
from f1_worker.jobs.fantasy_scoring import score_race, snapshot_picks_at_lock
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

YEAR = 2090
TEAM_OF = {f"mw_d{i}": f"mw_t{(i + 1) // 2}" for i in range(1, 9)}
# ref -> (grid, position, status); qualifying is d1..d8 in order.
RACE = {
    "mw_d1": (1, 1, "Finished"),
    "mw_d2": (2, 3, "Finished"),
    "mw_d3": (3, 2, "Finished"),  # also the fastest lap
    "mw_d4": (4, 18, "Engine"),  # DNF
    "mw_d5": (None, 19, "Did not start"),
    "mw_d6": (6, 4, "+1 Lap"),
    "mw_d7": (7, 5, "Finished"),
    "mw_d8": (8, 6, "Disqualified"),
}
SPRINT = ["mw_d2", "mw_d1", "mw_d3", "mw_d4", "mw_d5", "mw_d6", "mw_d7", "mw_d8"]
TEAMS = {
    "Alpha": (
        "mw_alice",
        ["mw_d1", "mw_d2", "mw_d3", "mw_d6", "mw_d7"],
        ["mw_t1", "mw_t3"],
        "mw_d1",
    ),
    "Bravo": ("mw_bob", ["mw_d3", "mw_d4", "mw_d5", "mw_d6", "mw_d8"], ["mw_t2", "mw_t4"], "mw_d5"),
    "Charlie": (
        "mw_carol",
        ["mw_d2", "mw_d4", "mw_d5", "mw_d7", "mw_d8"],
        ["mw_t1", "mw_t2"],
        "mw_d4",
    ),
}
Factory = async_sessionmaker[AsyncSession]


async def _seed(s: AsyncSession) -> uuid.UUID:
    season = Season(year=YEAR)
    teams = {ref: Team(ref=ref, name=ref.upper()) for ref in sorted(set(TEAM_OF.values()))}
    drivers = {ref: Driver(ref=ref, given_name="Mock", family_name=ref) for ref in TEAM_OF}
    s.add_all([season, *teams.values(), *drivers.values()])
    await s.flush()
    race = Race(
        season_id=season.id,
        round=1,
        name="Mock GP",
        circuit_name="Mock Ring",
        race_date=date(YEAR, 3, 1),
    )
    s.add(race)
    await s.flush()
    start = datetime(YEAR, 3, 1, 14, tzinfo=UTC)
    sessions = {
        typ: RaceSession(
            race_id=race.id, type=typ, starts_at=start - timedelta(days=d), status="finished"
        )
        for typ, d in (("Q", 2), ("SPRINT", 1), ("R", 0))
    }
    s.add_all(sessions.values())
    # Picks are saved before qualifying (lock), then snapshotted by the real job below.
    for name, (user, drv, cons, captain) in TEAMS.items():
        team = FantasyTeam(user_id=user, season_id=season.id, name=name, captain_ref=captain)
        s.add(team)
        await s.flush()
        s.add_all(FantasyPick(team_id=team.id, ref=r, kind="driver") for r in drv)
        s.add_all(FantasyPick(team_id=team.id, ref=r, kind="constructor") for r in cons)
    league = League(
        name="Mock League", owner_user_id="mw_alice", invite_code="MWMWMWMW", season_id=season.id
    )
    s.add(league)
    await s.flush()
    s.add_all(LeagueMember(league_id=league.id, user_id=u) for u, *_ in TEAMS.values())
    await s.flush()
    for i, (ref, (grid, pos, status)) in enumerate(RACE.items(), start=1):
        common = {
            "race_id": race.id,
            "driver_id": drivers[ref].id,
            "team_id": teams[TEAM_OF[ref]].id,
        }
        s.add(SessionResult(session_type="Q", position=i, grid=None, status=None, **common))
        s.add(
            SessionResult(
                session_type="SPRINT",
                position=SPRINT.index(ref) + 1,
                grid=None,
                status="Finished",
                **common,
            )
        )
        s.add(SessionResult(session_type="R", position=pos, grid=grid, status=status, **common))
    for ref, ms in (("mw_d1", 81_200), ("mw_d3", 80_900), ("mw_d2", 81_500)):
        s.add(
            LapRecord(
                race_session_id=sessions["R"].id,
                driver_id=drivers[ref].id,
                lap_number=40,
                lap_time_ms=ms,
            )
        )
    await s.commit()
    return race.id


async def run(session_factory: Factory) -> list[tuple[int, str, int]]:
    async with session_factory() as s:
        season_id = (
            await s.execute(select(Season.id).where(Season.year == YEAR))
        ).scalar_one_or_none()
        if season_id is None:
            race_id = await _seed(s)
        else:
            race_id = (
                await s.execute(select(Race.id).where(Race.season_id == season_id, Race.round == 1))
            ).scalar_one()
    await snapshot_picks_at_lock(session_factory, race_id)
    await score_race(session_factory, race_id)
    async with session_factory() as s:
        rows = (
            await s.execute(
                select(FantasyTeam, FantasyScore.total)
                .join(FantasyScore, FantasyScore.team_id == FantasyTeam.id)
                .where(FantasyScore.race_id == race_id)
            )
        ).all()
    ranked = rank([TeamTotals(str(t.id), t.name, t.created_at, {1: total}) for t, total in rows])
    return [(r.rank, r.name, r.total) for r in ranked]


async def main() -> None:
    engine = make_engine(os.environ["DATABASE_URL"])
    try:
        for pos, name, total in await run(make_session_factory(engine)):
            print(f"{pos:>2}  {name:<10} {total:>4}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
