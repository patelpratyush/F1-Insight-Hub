"""Fantasy leaderboards: global (cached) and league scope, tiebreaks, `me`, privacy."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from auth_fixtures import headers_for
from f1_db.models import FantasyScore, FantasyTeam, League, LeagueMember, Race, Season
from f1_db.session import make_engine, make_session_factory
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

YEAR = 1998
Factory = async_sessionmaker[AsyncSession]
T0 = datetime(1998, 1, 1, tzinfo=UTC)
# user -> (display name, per-round points). A and B tie on 40: one round win each, best
# round 30 each, so A's earlier team creation wins. D has a team but no scores yet.
USERS = {
    "u-a": ("Alice", {1: 10, 2: 30}),
    "u-b": ("Bob", {1: 30, 2: 10}),
    "u-c": ("carol@example.com", {1: 5}),
    "u-d": ("Dan", {}),
}


@pytest.fixture
async def world(pg_url: str, redis_url: str) -> AsyncIterator[dict[str, uuid.UUID]]:
    redis = Redis.from_url(redis_url)
    await redis.flushdb()
    await redis.aclose()
    engine = make_engine(pg_url)
    f = make_session_factory(engine)
    async with f() as s:
        await s.execute(text("truncate seasons, drivers, teams cascade"))
        # Better Auth owns this table in production; tests create the columns we read.
        await s.execute(
            text(
                'create table if not exists auth."user"'
                " (id text primary key, name text, email text)"
            )
        )
        await s.execute(text('truncate auth."user"'))
        season = Season(year=YEAR)
        s.add(season)
        await s.flush()
        races = {}
        for rnd in (1, 2):
            races[rnd] = Race(
                season_id=season.id,
                round=rnd,
                name=f"GP{rnd}",
                circuit_name="C",
                race_date=date(YEAR, 3, rnd),
            )
        s.add_all(races.values())
        ids: dict[str, uuid.UUID] = {"season": season.id}
        for i, (user, (name, per_race)) in enumerate(USERS.items()):
            await s.execute(
                text('insert into auth."user" (id, name, email) values (:i, :n, :e)'),
                {"i": user, "n": name, "e": f"{user}@mail.test"},
            )
            team = FantasyTeam(
                user_id=user,
                season_id=season.id,
                name=f"{name[0].upper()} team",
                captain_ref="x",
                created_at=T0 + timedelta(days=i),
            )
            s.add(team)
            await s.flush()
            ids[user] = team.id
            for rnd, pts in per_race.items():
                s.add(
                    FantasyScore(
                        team_id=team.id,
                        race_id=races[rnd].id,
                        rules_version=1,
                        total=pts,
                        breakdown_json={},
                    )
                )
        league = League(
            name="Pals", owner_user_id="u-a", invite_code="ABCDEFGH", season_id=season.id
        )
        empty = League(
            name="Empty", owner_user_id="u-x", invite_code="HGFEDCBA", season_id=season.id
        )
        s.add_all([league, empty])
        await s.flush()
        s.add_all([LeagueMember(league_id=league.id, user_id=u) for u in ("u-a", "u-c")])
        s.add(LeagueMember(league_id=empty.id, user_id="u-x"))
        ids["league"], ids["empty"], ids["race1"] = league.id, empty.id, races[1].id
        await s.commit()
    yield ids
    await engine.dispose()


async def board(client: AsyncClient, user: str, **params: int | str) -> dict[str, Any]:
    r = await client.get(
        "/v1/fantasy/leaderboard", params={"season": YEAR, **params}, headers=headers_for(user)
    )
    assert r.status_code == 200, r.text
    body: dict[str, Any] = r.json()
    return body


async def test_global_ranking_with_tiebreaks_trend_and_privacy(
    client: AsyncClient, world: dict[str, uuid.UUID]
) -> None:
    b = await board(client, "u-b")
    assert [(e["rank"], e["team_name"], e["total"]) for e in b["entries"]] == [
        (1, "A team", 40),
        (2, "B team", 40),
        (3, "C team", 5),
        (4, "D team", 0),
    ]
    assert b["entries"][0] == {
        "rank": 1,
        "team_name": "A team",
        "user_display": "Alice",
        "total": 40,
        "last_round": 30,
        "trend": "up",
    }
    assert [e["trend"] for e in b["entries"]] == ["up", "down", "same", "same"]
    # Names that are email addresses are never shown; no ids or emails anywhere.
    assert b["entries"][2]["user_display"] == "Player"
    assert "@" not in str(b) and "u-a" not in str(b)
    assert b["me"]["team_name"] == "B team" and b["me"]["rank"] == 2
    assert b["total_entries"] == 4 and b["updated_at"]


async def test_pagination_and_me_off_page(client: AsyncClient, world: dict[str, uuid.UUID]) -> None:
    b = await board(client, "u-a", page=2, page_size=2)
    assert [e["team_name"] for e in b["entries"]] == ["C team", "D team"]
    assert b["me"]["team_name"] == "A team" and b["me"]["rank"] == 1
    assert (await board(client, "u-a", page=3, page_size=2))["entries"] == []
    r = await client.get(
        "/v1/fantasy/leaderboard",
        params={"season": YEAR, "page_size": 101},
        headers=headers_for("u-a"),
    )
    assert r.status_code == 422


async def test_me_is_null_without_a_team(client: AsyncClient, world: dict[str, uuid.UUID]) -> None:
    assert (await board(client, "nobody"))["me"] is None


async def test_league_scope_is_members_only(
    client: AsyncClient, world: dict[str, uuid.UUID]
) -> None:
    scope = f"league:{world['league']}"
    b = await board(client, "u-c", scope=scope)
    assert [(e["rank"], e["team_name"]) for e in b["entries"]] == [(1, "A team"), (2, "C team")]
    for user, sc in (("u-b", scope), ("u-a", f"league:{uuid.uuid4()}")):
        r = await client.get(
            "/v1/fantasy/leaderboard",
            params={"season": YEAR, "scope": sc},
            headers=headers_for(user),
        )
        assert r.status_code == 404
    bad = await client.get(
        "/v1/fantasy/leaderboard",
        params={"season": YEAR, "scope": "league:nope"},
        headers=headers_for("u-a"),
    )
    assert bad.status_code == 422


async def test_empty_league_has_no_entries(
    client: AsyncClient, world: dict[str, uuid.UUID]
) -> None:
    b = await board(client, "u-x", scope=f"league:{world['empty']}")
    assert b["entries"] == [] and b["me"] is None


async def test_latest_rules_version_per_race_counts(
    client: AsyncClient, world: dict[str, uuid.UUID], pg_url: str
) -> None:
    engine = make_engine(pg_url)
    async with make_session_factory(engine)() as s:
        s.add(
            FantasyScore(
                team_id=world["u-c"],
                race_id=world["race1"],
                rules_version=2,
                total=50,
                breakdown_json={},
            )
        )
        await s.commit()
    await engine.dispose()
    b = await board(client, "u-c", scope=f"league:{world['league']}")  # league: not cached
    assert b["entries"][0]["team_name"] == "C team" and b["entries"][0]["total"] == 50


async def test_global_is_cached_for_60_seconds(
    client: AsyncClient, world: dict[str, uuid.UUID], pg_url: str, redis_url: str
) -> None:
    first = await board(client, "u-a")
    engine = make_engine(pg_url)
    async with make_session_factory(engine)() as s:
        await s.execute(text("update fantasy_scores set total = total + 100"))
        await s.commit()
    await engine.dispose()
    assert (await board(client, "u-a"))["entries"] == first["entries"]
    redis = Redis.from_url(redis_url)
    keys = await redis.keys("lb:*")
    assert keys and 0 < await redis.ttl(keys[0]) <= 60
    await redis.flushdb()
    await redis.aclose()
    assert (await board(client, "u-a"))["entries"][0][
        "total"
    ] == 240  # +100 on each of A's two races


async def test_requires_auth_and_known_season(
    client: AsyncClient, world: dict[str, uuid.UUID]
) -> None:
    assert (await client.get("/v1/fantasy/leaderboard", params={"season": YEAR})).status_code == 401
    r = await client.get(
        "/v1/fantasy/leaderboard", params={"season": 1999}, headers=headers_for("u-a")
    )
    assert r.status_code == 404
