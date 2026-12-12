"""Fantasy team save/read with the lock taken from the database clock."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, date, datetime
from typing import Any

import pytest
from f1_db.models import (
    Driver,
    FantasyPick,
    FantasyPrice,
    FantasyTeam,
    Race,
    RaceSession,
    Season,
    Team,
)
from f1_db.session import make_engine, make_session_factory
from httpx import AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

YEAR = 1998
DRIVER_PRICES = {"fd1": 150, "fd2": 150, "fd3": 150, "fd4": 150, "fd5": 150, "fd6": 151, "fd7": 100}
TEAM_PRICES = {"ft1": 125, "ft2": 125, "ft3": 80}
VALID: dict[str, Any] = {
    "season": YEAR,
    "name": "Box Box Box",
    "driver_refs": ["fd1", "fd2", "fd3", "fd4", "fd5"],
    "constructor_refs": ["ft1", "ft2"],
    "captain_ref": "fd1",
}
SetLock = Callable[[str], Awaitable[None]]


@pytest.fixture
async def factory(pg_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = make_engine(pg_url)
    f = make_session_factory(engine)
    async with f() as s:
        await s.execute(text("truncate seasons, drivers, teams cascade"))
        season = Season(year=YEAR)
        s.add(season)
        s.add_all(Team(ref=r, name=r.upper()) for r in TEAM_PRICES)
        s.add_all(Driver(ref=r, given_name="Fast", family_name=r.upper()) for r in DRIVER_PRICES)
        await s.flush()
        for rnd in (1, 2):
            race = Race(
                season_id=season.id,
                round=rnd,
                name=f"GP {rnd}",
                circuit_name="C",
                race_date=date(YEAR, 3, rnd),
            )
            s.add(race)
            await s.flush()
            # Real times are set relative to the database clock below.
            for typ in ("Q", "R"):
                s.add(
                    RaceSession(
                        race_id=race.id, type=typ, starts_at=datetime(YEAR, 1, 1, tzinfo=UTC)
                    )
                )
        s.add_all(
            FantasyPrice(season_id=season.id, round=1, ref=r, kind="driver", price=p)
            for r, p in DRIVER_PRICES.items()
        )
        s.add_all(
            FantasyPrice(season_id=season.id, round=1, ref=r, kind="constructor", price=p)
            for r, p in TEAM_PRICES.items()
        )
        await s.flush()
        await s.execute(
            text(
                "update race_sessions rs set starts_at = now() + make_interval(days => r.round * 7"
                " + case when rs.type = 'R' then 1 else 0 end) from races r where r.id = rs.race_id"
            )
        )
        await s.commit()
    yield f
    await engine.dispose()


@pytest.fixture
def freeze_db_time(factory: async_sessionmaker[AsyncSession]) -> SetLock:
    """Moves round 1 qualifying to now() + offset: the database is the clock."""

    async def set_lock(offset: str) -> None:
        async with factory() as s:
            await s.execute(
                text(
                    "update race_sessions rs"
                    " set starts_at = now() + cast(cast(:o as text) as interval)"
                    " from races r where r.id = rs.race_id and r.round = 1 and rs.type = 'Q'"
                ),
                {"o": offset},
            )
            await s.commit()

    return set_lock


async def test_save_valid_team_then_read_back(
    client: AsyncClient, auth_headers: dict[str, str], factory: async_sessionmaker[AsyncSession]
) -> None:
    r = await client.put("/v1/fantasy/me/team", json=VALID, headers=auth_headers)
    assert r.status_code == 200, r.text
    got = (
        await client.get("/v1/fantasy/me/team", params={"season": YEAR}, headers=auth_headers)
    ).json()
    assert got == r.json()
    assert got["team"] == {
        "name": "Box Box Box",
        "driver_refs": ["fd1", "fd2", "fd3", "fd4", "fd5"],
        "constructor_refs": ["ft1", "ft2"],
        "captain_ref": "fd1",
        "cost": 1000,
    }
    assert got["round"] == 1 and got["locked"] is False and got["budget"] == 1000
    assert got["locks_at"] is not None
    assert {p["ref"]: p["price"] for p in got["prices"]["drivers"]} == DRIVER_PRICES
    assert {p["ref"] for p in got["prices"]["constructors"]} == set(TEAM_PRICES)
    assert got["prices"]["drivers"][0]["name"] == "Fast FD1"


async def test_no_team_yet_returns_state_without_team(
    client: AsyncClient, auth_headers: dict[str, str], factory: async_sessionmaker[AsyncSession]
) -> None:
    got = await client.get("/v1/fantasy/me/team", params={"season": YEAR}, headers=auth_headers)
    assert got.status_code == 200
    assert got.json()["team"] is None


@pytest.mark.parametrize(
    "change,code",
    [
        ({"driver_refs": ["fd1", "fd2", "fd3", "fd4", "fd6"]}, "OVER_BUDGET"),
        ({"driver_refs": ["fd1", "fd2", "fd3", "fd4"]}, "WRONG_DRIVER_COUNT"),
        ({"captain_ref": "fd7"}, "CAPTAIN_NOT_IN_TEAM"),
        ({"constructor_refs": ["ft1", "ft1"]}, "DUPLICATE_PICK"),
    ],
)
async def test_over_budget_is_422_with_code(
    client: AsyncClient,
    auth_headers: dict[str, str],
    factory: async_sessionmaker[AsyncSession],
    change: dict[str, Any],
    code: str,
) -> None:
    r = await client.put("/v1/fantasy/me/team", json={**VALID, **change}, headers=auth_headers)
    assert r.status_code == 422
    assert r.json()["code"] == code


async def test_unknown_driver_ref_is_422(
    client: AsyncClient, auth_headers: dict[str, str], factory: async_sessionmaker[AsyncSession]
) -> None:
    body = {**VALID, "driver_refs": ["fd1", "fd2", "fd3", "fd4", "nobody"]}
    r = await client.put("/v1/fantasy/me/team", json=body, headers=auth_headers)
    assert r.status_code == 422
    assert r.json()["code"] == "UNKNOWN_DRIVER"


async def test_name_length_is_validated(
    client: AsyncClient, auth_headers: dict[str, str], factory: async_sessionmaker[AsyncSession]
) -> None:
    for name in ("ab", "x" * 31):
        r = await client.put(
            "/v1/fantasy/me/team", json={**VALID, "name": name}, headers=auth_headers
        )
        assert r.status_code == 422


async def test_edit_after_lock_is_409_with_locks_at(
    client: AsyncClient, auth_headers: dict[str, str], freeze_db_time: SetLock
) -> None:
    assert (
        await client.put("/v1/fantasy/me/team", json=VALID, headers=auth_headers)
    ).status_code == 200
    await freeze_db_time("-1 second")
    r = await client.put(
        "/v1/fantasy/me/team", json={**VALID, "captain_ref": "fd2"}, headers=auth_headers
    )
    assert r.status_code == 409
    assert r.json()["code"] == "LOCKED"
    assert datetime.fromisoformat(r.json()["locks_at"]) < datetime.now(UTC)
    state = (
        await client.get("/v1/fantasy/me/team", params={"season": YEAR}, headers=auth_headers)
    ).json()
    assert state["locked"] is True and state["team"]["captain_ref"] == "fd1"


async def test_save_at_exact_lock_instant_is_rejected(
    client: AsyncClient, auth_headers: dict[str, str], freeze_db_time: SetLock
) -> None:
    await freeze_db_time("0 seconds")  # locks_at == the database's now()
    r = await client.put("/v1/fantasy/me/team", json=VALID, headers=auth_headers)
    assert r.status_code == 409
    assert r.json()["code"] == "LOCKED"


async def test_next_round_opens_once_the_race_finishes(
    client: AsyncClient,
    auth_headers: dict[str, str],
    freeze_db_time: SetLock,
    factory: async_sessionmaker[AsyncSession],
) -> None:
    await freeze_db_time("-1 hour")
    async with factory() as s:
        await s.execute(
            text(
                "update race_sessions set status = 'finished' where type = 'R'"
                " and race_id = (select id from races where round = 1)"
            )
        )
        await s.commit()
    r = await client.put("/v1/fantasy/me/team", json=VALID, headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["round"] == 2 and r.json()["locked"] is False


async def test_concurrent_saves_serialise_and_last_valid_wins(
    client: AsyncClient, auth_headers: dict[str, str], factory: async_sessionmaker[AsyncSession]
) -> None:
    bodies = [{**VALID, "name": f"Team {i}", "captain_ref": f"fd{i}"} for i in range(1, 6)]
    rs = await asyncio.gather(
        *[client.put("/v1/fantasy/me/team", json=b, headers=auth_headers) for b in bodies]
    )
    assert [r.status_code for r in rs] == [200] * 5
    async with factory() as s:
        teams = (await s.execute(select(FantasyTeam))).scalars().all()
        picks = (await s.execute(select(func.count()).select_from(FantasyPick))).scalar_one()
    assert len(teams) == 1 and picks == 7
    assert teams[0].captain_ref == teams[0].name.replace("Team ", "fd")  # one save, not a mix


async def test_other_users_team_is_not_readable(
    client: AsyncClient,
    auth_headers: dict[str, str],
    other_headers: dict[str, str],
    factory: async_sessionmaker[AsyncSession],
) -> None:
    assert (
        await client.put("/v1/fantasy/me/team", json=VALID, headers=auth_headers)
    ).status_code == 200
    other = await client.get("/v1/fantasy/me/team", params={"season": YEAR}, headers=other_headers)
    assert other.status_code == 200 and other.json()["team"] is None


async def test_unauthenticated_is_401(client: AsyncClient) -> None:
    assert (await client.get("/v1/fantasy/me/team", params={"season": YEAR})).status_code == 401
    assert (await client.put("/v1/fantasy/me/team", json=VALID)).status_code == 401


async def test_unknown_season_is_404(
    client: AsyncClient, auth_headers: dict[str, str], factory: async_sessionmaker[AsyncSession]
) -> None:
    r = await client.put(
        "/v1/fantasy/me/team", json={**VALID, "season": 1999}, headers=auth_headers
    )
    assert r.status_code == 404


async def test_prices_use_latest_round_at_or_before_requested(
    client: AsyncClient, factory: async_sessionmaker[AsyncSession]
) -> None:
    async with factory() as s:
        season_id = (await s.execute(select(Season.id).where(Season.year == YEAR))).scalar_one()
        s.add(FantasyPrice(season_id=season_id, round=2, ref="fd1", kind="driver", price=155))
        await s.commit()
    r1 = (await client.get("/v1/fantasy/prices", params={"season": YEAR, "round": 1})).json()
    r2 = (await client.get("/v1/fantasy/prices", params={"season": YEAR, "round": 2})).json()
    assert {p["ref"]: p["price"] for p in r1["drivers"]}["fd1"] == 150
    assert {p["ref"]: p["price"] for p in r2["drivers"]}["fd1"] == 155
    assert {p["ref"]: p["price"] for p in r2["drivers"]}["fd2"] == 150
    current = (await client.get("/v1/fantasy/prices", params={"season": YEAR})).json()
    assert current["round"] == 1
