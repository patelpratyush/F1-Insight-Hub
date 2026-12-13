"""Fantasy admin: role-gated rules versions, activation and rescoring, all audit-logged."""

import uuid
from collections.abc import AsyncIterator
from datetime import date
from typing import Any

import pytest
from auth_fixtures import headers_for
from f1_db.models import AdminAudit, Race, ScoringRule, Season
from f1_db.session import make_engine, make_session_factory
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

Factory = async_sessionmaker[AsyncSession]
ADMIN = headers_for("admin-1", role="admin")
RULES: dict[str, Any] = {
    "race_points": [25, 18, 15, 12, 10, 8, 6, 4, 2, 1],
    "qualifying_points": [10, 9, 8, 7, 6, 5, 4, 3, 2, 1],
    "position_gained": 1,
    "position_lost": -1,
    "fastest_lap": 5,
    "dnf": -10,
    "dns": 0,
    "sprint_points": [8, 7, 6, 5, 4, 3, 2, 1],
    "constructor_both_points_bonus": 5,
    "captain_multiplier": 3,
}


@pytest.fixture
async def factory(pg_url: str, redis_url: str) -> AsyncIterator[tuple[Factory, uuid.UUID]]:
    redis = Redis.from_url(redis_url)
    await redis.flushdb()
    await redis.aclose()
    engine = make_engine(pg_url)
    f = make_session_factory(engine)
    async with f() as s:
        await s.execute(text("truncate seasons, drivers, teams, admin_audit cascade"))
        await s.execute(text("delete from scoring_rules where version <> 1"))
        await s.execute(text("update scoring_rules set active = true where version = 1"))
        season = Season(year=1998)
        s.add(season)
        await s.flush()
        race = Race(
            season_id=season.id, round=1, name="GP", circuit_name="C", race_date=date(1998, 3, 1)
        )
        s.add(race)
        await s.commit()
        race_id = race.id
    yield f, race_id
    await engine.dispose()


async def audits(f: Factory) -> list[AdminAudit]:
    async with f() as s:
        return list((await s.execute(select(AdminAudit).order_by(AdminAudit.created_at))).scalars())


async def test_non_admin_is_403_and_anonymous_401(
    client: AsyncClient, factory: tuple[Factory, uuid.UUID]
) -> None:
    f, race_id = factory
    calls = [
        ("/v1/admin/fantasy/rules", RULES),
        ("/v1/admin/fantasy/rules/1/activate", None),
        ("/v1/admin/fantasy/rescore", {"race_id": str(race_id), "rules_version": 1}),
    ]
    for url, body in calls:
        assert (await client.post(url, json=body, headers=headers_for())).status_code == 403
        assert (
            await client.post(url, json=body, headers=headers_for(role="editor"))
        ).status_code == 403
        assert (await client.post(url, json=body)).status_code == 401
    assert await audits(f) == []


async def test_create_rules_makes_an_inactive_new_version_and_audits(
    client: AsyncClient, factory: tuple[Factory, uuid.UUID]
) -> None:
    f, _ = factory
    r = await client.post("/v1/admin/fantasy/rules", json=RULES, headers=ADMIN)
    assert r.status_code == 201, r.text
    assert r.json() == {"version": 2, "active": False}
    async with f() as s:
        v2 = (await s.execute(select(ScoringRule).where(ScoringRule.version == 2))).scalar_one()
        active = (
            (await s.execute(select(ScoringRule.version).where(ScoringRule.active))).scalars().all()
        )
    assert v2.rules_json == RULES and active == [1]
    [a] = await audits(f)
    assert (a.actor_user_id, a.action) == ("admin-1", "rules.create")
    assert a.payload["version"] == 2 and a.payload["rules"]["captain_multiplier"] == 3


async def test_invalid_rules_are_422(
    client: AsyncClient, factory: tuple[Factory, uuid.UUID]
) -> None:
    for bad in ({**RULES, "race_points": []}, {**RULES, "captain_multiplier": 0}, {"dnf": -10}):
        assert (
            await client.post("/v1/admin/fantasy/rules", json=bad, headers=ADMIN)
        ).status_code == 422


async def test_activation_switches_the_scoring_version(
    client: AsyncClient, factory: tuple[Factory, uuid.UUID]
) -> None:
    f, _ = factory
    await client.post("/v1/admin/fantasy/rules", json=RULES, headers=ADMIN)
    r = await client.post("/v1/admin/fantasy/rules/2/activate", headers=ADMIN)
    assert r.status_code == 200 and r.json() == {"version": 2, "active": True}
    async with f() as s:
        active = (
            (await s.execute(select(ScoringRule.version).where(ScoringRule.active))).scalars().all()
        )
    assert active == [2]
    assert (
        await client.post("/v1/admin/fantasy/rules/99/activate", headers=ADMIN)
    ).status_code == 404
    assert [a.action for a in await audits(f)] == ["rules.create", "rules.activate"]


async def test_rescore_enqueues_a_job_and_audits(
    client: AsyncClient, factory: tuple[Factory, uuid.UUID], redis_url: str
) -> None:
    f, race_id = factory
    body = {"race_id": str(race_id), "rules_version": 1}
    r = await client.post("/v1/admin/fantasy/rescore", json=body, headers=ADMIN)
    assert r.status_code == 202 and r.json() == {"queued": True}
    redis = Redis.from_url(redis_url)
    assert await redis.zcard("arq:queue") == 1
    assert await redis.exists(f"arq:job:rescore:{race_id}:1")
    await redis.aclose()
    [a] = await audits(f)
    assert a.action == "fantasy.rescore" and a.payload == body
    unknown_race = {"race_id": str(uuid.uuid4()), "rules_version": 1}
    assert (
        await client.post("/v1/admin/fantasy/rescore", json=unknown_race, headers=ADMIN)
    ).status_code == 404
    unknown_version = {"race_id": str(race_id), "rules_version": 42}
    assert (
        await client.post("/v1/admin/fantasy/rescore", json=unknown_version, headers=ADMIN)
    ).status_code == 404
