"""Lock snapshots, idempotent scoring, price updates and the fantasy tick."""

import asyncio
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from f1_db.models import (
    ConstructorStanding,
    Driver,
    DriverStanding,
    FantasyPick,
    FantasyPickHistory,
    FantasyPrice,
    FantasyScore,
    FantasyTeam,
    LapRecord,
    Race,
    RaceSession,
    ScoringRule,
    Season,
    SessionResult,
    Team,
)
from f1_worker.jobs.fantasy_pricing import seed_initial_prices, update_round_prices
from f1_worker.jobs.fantasy_scoring import (
    map_status,
    score_race,
    snapshot_picks_at_lock,
    tick_fantasy,
)
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

Factory = async_sessionmaker[AsyncSession]
YEAR = 2091
TEAM_OF = {"d1": "t1", "d2": "t1", "d3": "t2", "d4": "t2", "d5": "t3", "d6": "t3"}
# (grid, position, status) in the race; qualifying order is d1..d6.
RACE = {
    "d1": (1, 1, "Finished"),
    "d2": (3, 2, "Finished"),
    "d3": (2, 3, "+1 Lap"),
    "d4": (None, 20, "Did not start"),
    "d5": (5, 5, "Disqualified"),
    "d6": (6, 6, "Engine"),
}
PICKS = (["d1", "d2", "d3", "d4", "d5"], ["t1", "t2"], "d1")
# d1 35x2, d2 9+18+1+5(fastest lap), d3 8+15-1, d4 DNS keeps quali 7, d5 DSQ 0,
# t1 35+33+5 bonus, t2 22+7 (no bonus: d4 did not finish).
EXPECTED = {"d1": 70, "d2": 33, "d3": 22, "d4": 7, "d5": 0, "t1": 73, "t2": 29}


@dataclass
class World:
    season_id: uuid.UUID
    race_id: uuid.UUID


@pytest.fixture
async def world(session_factory: Factory) -> World:
    async with session_factory() as s:
        await s.execute(text("truncate seasons, drivers, teams cascade"))
        await s.execute(text("delete from scoring_rules where version <> 1"))
        await s.execute(text("update scoring_rules set active = true where version = 1"))
        season = Season(year=YEAR)
        teams = {r: Team(ref=r, name=r.upper()) for r in sorted(set(TEAM_OF.values()))}
        drivers = {r: Driver(ref=r, given_name="G", family_name=r) for r in TEAM_OF}
        s.add_all([season, *teams.values(), *drivers.values()])
        await s.flush()
        race = Race(
            season_id=season.id, round=1, name="GP", circuit_name="C", race_date=date(YEAR, 3, 1)
        )
        s.add(race)
        await s.flush()
        past = datetime.now(UTC) - timedelta(hours=3)
        q = RaceSession(
            race_id=race.id, type="Q", starts_at=past - timedelta(days=1), status="finished"
        )
        r = RaceSession(race_id=race.id, type="R", starts_at=past, status="finished")
        s.add_all([q, r])
        await s.flush()
        for i, (ref, (grid, pos, status)) in enumerate(RACE.items(), start=1):
            common = dict(
                race_id=race.id, driver_id=drivers[ref].id, team_id=teams[TEAM_OF[ref]].id
            )
            s.add(SessionResult(session_type="Q", position=i, grid=None, status=None, **common))
            s.add(SessionResult(session_type="R", position=pos, grid=grid, status=status, **common))
        for ref, ms in (("d1", 81000), ("d2", 80500), ("d3", 82000)):
            s.add(
                LapRecord(
                    race_session_id=r.id, driver_id=drivers[ref].id, lap_number=10, lap_time_ms=ms
                )
            )
        for ref in TEAM_OF:
            s.add(FantasyPrice(season_id=season.id, round=1, ref=ref, kind="driver", price=150))
        for ref in teams:
            s.add(
                FantasyPrice(season_id=season.id, round=1, ref=ref, kind="constructor", price=150)
            )
        await s.commit()
        return World(season.id, race.id)


async def make_team(
    f: Factory, w: World, user: str, picks: tuple[list[str], list[str], str] = PICKS
) -> uuid.UUID:
    drivers, constructors, captain = picks
    async with f() as s:
        team = FantasyTeam(
            user_id=user, season_id=w.season_id, name=f"{user} team", captain_ref=captain
        )
        s.add(team)
        await s.flush()
        s.add_all(FantasyPick(team_id=team.id, ref=r, kind="driver") for r in drivers)
        s.add_all(FantasyPick(team_id=team.id, ref=r, kind="constructor") for r in constructors)
        await s.commit()
        return team.id


async def scores(f: Factory) -> list[FantasyScore]:
    async with f() as s:
        return list(
            (await s.execute(select(FantasyScore).order_by(FantasyScore.rules_version))).scalars()
        )


def test_status_mapping() -> None:
    assert [map_status(x) for x in ("Finished", "+1 Lap", "+3 Laps", "Lapped", None)] == [
        "finished"
    ] * 5
    assert map_status("Did not start") == "dns"
    assert map_status("Disqualified") == "dsq"
    assert map_status("Engine") == map_status("Collision") == map_status("Retired") == "dnf"


async def test_scores_use_locked_snapshot_not_later_edits(
    session_factory: Factory, world: World
) -> None:
    team_id = await make_team(session_factory, world, "u1")
    assert await snapshot_picks_at_lock(session_factory, world.race_id) == 1
    async with session_factory() as s:  # an edit after lock must not count
        await s.execute(update(FantasyTeam).values(captain_ref="d2"))
        await s.execute(text("update fantasy_picks set ref = 'd6' where ref = 'd5'"))
        await s.commit()
    assert await score_race(session_factory, world.race_id) == 1
    [row] = await scores(session_factory)
    assert row.team_id == team_id and row.rules_version == 1
    assert row.breakdown_json == EXPECTED
    assert row.total == sum(EXPECTED.values()) == 234


async def test_snapshot_is_idempotent(session_factory: Factory, world: World) -> None:
    await make_team(session_factory, world, "u1")
    assert await snapshot_picks_at_lock(session_factory, world.race_id) == 1
    assert await snapshot_picks_at_lock(session_factory, world.race_id) == 0
    async with session_factory() as s:
        [h] = (await s.execute(select(FantasyPickHistory))).scalars().all()
    assert h.round == 1 and h.snapshot_json["captain_ref"] == "d1"
    assert h.snapshot_json["driver_refs"] == PICKS[0]


async def test_scoring_twice_does_not_duplicate_rows(
    session_factory: Factory, world: World
) -> None:
    await make_team(session_factory, world, "u1")
    await snapshot_picks_at_lock(session_factory, world.race_id)
    assert await score_race(session_factory, world.race_id) == 1
    assert await score_race(session_factory, world.race_id) == 0
    assert len(await scores(session_factory)) == 1


async def test_concurrent_scoring_is_safe(session_factory: Factory, world: World) -> None:
    for u in ("u1", "u2", "u3"):
        await make_team(session_factory, world, u)
    await snapshot_picks_at_lock(session_factory, world.race_id)
    done = await asyncio.gather(*[score_race(session_factory, world.race_id) for _ in range(5)])
    assert sum(done) == 3
    rows = await scores(session_factory)
    assert len(rows) == 3 and {r.total for r in rows} == {234}


async def test_dns_and_dsq_statuses_mapped(session_factory: Factory, world: World) -> None:
    picks = (["d2", "d3", "d4", "d5", "d6"], ["t2", "t3"], "d4")
    await make_team(session_factory, world, "u1", picks)
    await snapshot_picks_at_lock(session_factory, world.race_id)
    await score_race(session_factory, world.race_id)
    [row] = await scores(session_factory)
    # d4 DNS captain: 7 x 2; d5 DSQ 0; d6 DNF 5 - 10; t3 = 0 + -5.
    assert row.breakdown_json["d4"] == 14
    assert row.breakdown_json["d5"] == 0
    assert row.breakdown_json["d6"] == -5
    assert row.breakdown_json["t3"] == -5


async def test_cancelled_race_is_skipped(session_factory: Factory, world: World) -> None:
    await make_team(session_factory, world, "u1")
    await snapshot_picks_at_lock(session_factory, world.race_id)
    async with session_factory() as s:
        await s.execute(
            update(RaceSession).where(RaceSession.type == "R").values(status="cancelled")
        )
        await s.commit()
    assert await score_race(session_factory, world.race_id) == 0
    assert await scores(session_factory) == []


async def test_rule_change_creates_new_rows_without_touching_old(
    session_factory: Factory, world: World
) -> None:
    await make_team(session_factory, world, "u1")
    await snapshot_picks_at_lock(session_factory, world.race_id)
    await score_race(session_factory, world.race_id)
    async with session_factory() as s:
        v1 = (await s.execute(select(ScoringRule).where(ScoringRule.version == 1))).scalar_one()
        await s.execute(update(ScoringRule).values(active=False))
        await s.flush()
        s.add(
            ScoringRule(
                version=2, rules_json={**v1.rules_json, "captain_multiplier": 3}, active=True
            )
        )
        await s.commit()
    assert await score_race(session_factory, world.race_id) == 1  # active version is now 2
    assert await score_race(session_factory, world.race_id, rules_version=1) == 0
    old, new = await scores(session_factory)
    assert (old.rules_version, old.total) == (1, 234)
    assert (new.rules_version, new.total) == (2, 234 + 35)


async def test_team_without_snapshot_is_skipped(session_factory: Factory, world: World) -> None:
    await make_team(session_factory, world, "early")
    await snapshot_picks_at_lock(session_factory, world.race_id)
    await make_team(session_factory, world, "late")  # saved after the lock: no snapshot
    assert await score_race(session_factory, world.race_id) == 1


async def test_update_round_prices_moves_next_round_within_cap(
    session_factory: Factory, world: World
) -> None:
    assert await update_round_prices(session_factory, world.race_id) == 9
    assert await update_round_prices(session_factory, world.race_id) == 0
    async with session_factory() as s:
        stmt = select(FantasyPrice.ref, FantasyPrice.price).where(FantasyPrice.round == 2)
        r2 = {r: p for r, p in await s.execute(stmt)}
    assert r2["d1"] == 155  # 35 points: target is the top price, capped at +5
    assert r2["d6"] == 145  # -5 points: target is the bottom price, capped at -5
    assert all(abs(p - 150) <= 5 for p in r2.values())


async def test_seed_initial_prices_from_latest_standings(
    session_factory: Factory, world: World
) -> None:
    async with session_factory() as s:
        await s.execute(text("delete from fantasy_prices"))
        teams = {t.ref: t.id for t in (await s.execute(select(Team))).scalars()}
        drivers = {d.ref: d.id for d in (await s.execute(select(Driver))).scalars()}
        for i, ref in enumerate(TEAM_OF):
            s.add(
                DriverStanding(
                    season_id=world.season_id,
                    round=1,
                    driver_id=drivers[ref],
                    team_id=teams[TEAM_OF[ref]],
                    position=i + 1,
                    points=Decimal(60 - 10 * i),
                    wins=0,
                )
            )
        for i, ref in enumerate(teams):
            s.add(
                ConstructorStanding(
                    season_id=world.season_id,
                    round=1,
                    team_id=teams[ref],
                    position=i + 1,
                    points=Decimal(90 - 30 * i),
                    wins=0,
                )
            )
        await s.commit()
    assert await seed_initial_prices(session_factory, YEAR) == 9
    assert await seed_initial_prices(session_factory, YEAR) == 0  # already priced
    async with session_factory() as s:
        prices = {r: p for r, p in await s.execute(select(FantasyPrice.ref, FantasyPrice.price))}
    assert prices["d1"] == 300 and prices["d6"] == 50
    assert prices["t1"] == 300 and prices["t3"] == 80


async def test_seed_prices_the_current_field_using_last_seasons_strength(
    session_factory: Factory, world: World
) -> None:
    """The field is this season's (from its results); last season only supplies strength.
    d6 is a rookie and t3 a new team (no history): median. A retired driver gets no price."""
    async with session_factory() as s:
        await s.execute(text("delete from fantasy_prices"))
        prev = Season(year=YEAR - 1)
        retired = Driver(ref="retired", given_name="Old", family_name="Timer")
        old_team = Team(ref="oldteam", name="Old Team")
        s.add_all([prev, retired, old_team])
        await s.flush()
        teams = {t.ref: t.id for t in (await s.execute(select(Team))).scalars()}
        drivers = {d.ref: d.id for d in (await s.execute(select(Driver))).scalars()}
        driver_pts = {"d1": 60, "d2": 50, "d3": 40, "d4": 30, "d5": 20, "retired": 100}
        for i, (ref, pts) in enumerate(driver_pts.items()):
            team = teams[TEAM_OF.get(ref, "oldteam")]
            s.add(
                DriverStanding(
                    season_id=prev.id,
                    round=22,
                    driver_id=drivers[ref],
                    team_id=team,
                    position=i + 1,
                    points=Decimal(pts),
                    wins=0,
                )
            )
        for i, (ref, pts) in enumerate({"t1": 90, "t2": 60, "oldteam": 30}.items()):
            s.add(
                ConstructorStanding(
                    season_id=prev.id,
                    round=22,
                    team_id=teams[ref],
                    position=i + 1,
                    points=Decimal(pts),
                    wins=0,
                )
            )
        await s.commit()
    assert await seed_initial_prices(session_factory, YEAR) == 9
    async with session_factory() as s:
        prices = {r: p for r, p in await s.execute(select(FantasyPrice.ref, FantasyPrice.price))}
    assert "retired" not in prices and "oldteam" not in prices
    assert prices["d1"] == 300 and prices["d5"] == 50
    assert prices["d6"] == 175  # rookie: median of the rated field
    assert prices["t1"] == 300 and prices["t2"] == 80
    assert prices["t3"] == 190  # new team: median of the rated constructors


async def test_tick_snapshots_at_lock_then_scores_and_reprices(
    session_factory: Factory, world: World
) -> None:
    await make_team(session_factory, world, "u1")
    async with session_factory() as s:  # qualifying has started, race not finished yet
        await s.execute(update(RaceSession).where(RaceSession.type == "R").values(status="live"))
        await s.commit()
    ctx = {"session_factory": session_factory}
    await tick_fantasy(ctx)
    assert await scores(session_factory) == []
    async with session_factory() as s:
        assert len((await s.execute(select(FantasyPickHistory))).scalars().all()) == 1
        await s.execute(
            update(RaceSession).where(RaceSession.type == "R").values(status="finished")
        )
        await s.commit()
    await tick_fantasy(ctx)
    await tick_fantasy(ctx)  # nothing left to do
    assert [r.total for r in await scores(session_factory)] == [234]
    async with session_factory() as s:
        n = len(
            (await s.execute(select(FantasyPrice).where(FantasyPrice.round == 2))).scalars().all()
        )
    assert n == 9


async def test_rescore_task_writes_requested_version_without_touching_old(
    session_factory: Factory, world: World
) -> None:
    from f1_worker.settings import WorkerSettings, rescore_task

    await make_team(session_factory, world, "u1")
    await snapshot_picks_at_lock(session_factory, world.race_id)
    await score_race(session_factory, world.race_id)
    async with session_factory() as s:
        v1 = (await s.execute(select(ScoringRule).where(ScoringRule.version == 1))).scalar_one()
        s.add(ScoringRule(version=2, rules_json={**v1.rules_json, "captain_multiplier": 3}))
        await s.commit()
    ctx = {"session_factory": session_factory}
    assert await rescore_task(ctx, str(world.race_id), 2) == 1  # inactive versions too
    assert await rescore_task(ctx, str(world.race_id), 2) == 0
    old, new = await scores(session_factory)
    assert (old.rules_version, old.total) == (1, 234)
    assert (new.rules_version, new.total) == (2, 234 + 35)
    assert any(getattr(f, "coroutine", f) is rescore_task for f in WorkerSettings.functions)
