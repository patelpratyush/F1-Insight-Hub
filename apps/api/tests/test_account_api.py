"""GDPR: the caller's export, and deletion gated on a recent sign-in."""

import json
import time
from collections.abc import AsyncIterator, Callable
from datetime import date
from typing import Any

import pytest
from asgi_lifespan import LifespanManager
from auth_fixtures import headers_for, trusting_verifier
from f1_api.config import Settings
from f1_api.main import create_app
from f1_db.models import (
    FantasyScore,
    FantasyTeam,
    Favorite,
    League,
    LeagueMember,
    NotificationOutbox,
    NotificationPrefs,
    PushSubscription,
    Race,
    Season,
)
from f1_db.session import make_engine, make_session_factory
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

Factory = async_sessionmaker[AsyncSession]
ME, OTHER = "acct-me", "acct-other"


def fresh(user: str, ttl: int = 300, purpose: str = "account-delete") -> dict[str, str]:
    """A web re-auth token: minted only after a password check, valid for 5 minutes."""
    return dict(headers_for(user, reauth=purpose, exp=int(time.time()) + ttl))


@pytest.fixture
async def world(pg_url: str, redis_url: str) -> AsyncIterator[Factory]:
    redis = Redis.from_url(redis_url)
    await redis.flushdb()
    await redis.aclose()
    engine = make_engine(pg_url)
    f = make_session_factory(engine)
    async with f() as s:
        await s.execute(
            text(
                "truncate seasons, drivers, teams, favorites, notification_prefs,"
                " push_subscriptions, notification_outbox, account_deletions cascade"
            )
        )
        # Better Auth owns these tables in production; tests create the columns we touch.
        await s.execute(
            text(
                'create table if not exists auth."user"'
                " (id text primary key, name text, email text)"
            )
        )
        await s.execute(
            text(
                'alter table auth."user" add column if not exists "createdAt"'
                " timestamptz not null default now()"
            )
        )
        for table in ("session", "account"):
            await s.execute(
                text(f'create table if not exists auth."{table}" (id text, "userId" text)')
            )
        await s.execute(text('truncate auth."user", auth."session", auth."account"'))
        season = Season(year=1997)
        s.add(season)
        await s.flush()
        race = Race(
            season_id=season.id, round=1, name="GP", circuit_name="C", race_date=date(1997, 3, 1)
        )
        s.add(race)
        await s.flush()
        for uid, name in ((ME, "Me Myself"), (OTHER, "Other Person")):
            await s.execute(
                text('insert into auth."user" (id, name, email) values (:i, :n, :e)'),
                {"i": uid, "n": name, "e": f"{uid}@mail.test"},
            )
            for table in ("session", "account"):
                await s.execute(
                    text(f'insert into auth."{table}" values (:i, :u)'),  # noqa: S608
                    {"i": f"{table}-{uid}", "u": uid},
                )
            s.add(Favorite(user_id=uid, kind="driver", ref=f"ref-{uid}"))
            s.add(NotificationPrefs(user_id=uid, email_enabled=True, topics={}))
            s.add(
                PushSubscription(
                    user_id=uid,
                    endpoint=f"https://push.test/{uid}",
                    p256dh=f"P256-{uid}",
                    auth=f"AUTH-{uid}",
                )
            )
            s.add(
                NotificationOutbox(
                    user_id=uid, event_id="e1", channel="email", payload_json={"to": uid}
                )
            )
            team = FantasyTeam(
                user_id=uid, season_id=season.id, name=f"Team {uid}", captain_ref="x"
            )
            s.add(team)
            await s.flush()
            s.add(
                FantasyScore(
                    team_id=team.id, race_id=race.id, rules_version=1, total=7, breakdown_json={}
                )
            )
        league = League(
            name="Shared", owner_user_id=OTHER, invite_code="ACCT0001", season_id=season.id
        )
        s.add(league)
        await s.flush()
        s.add_all([LeagueMember(league_id=league.id, user_id=u) for u in (OTHER, ME)])
        await s.commit()
    yield f
    await engine.dispose()


async def test_export_is_an_attachment_with_only_the_callers_data(
    client: AsyncClient, world: Factory
) -> None:
    r = await client.get("/v1/account/export", headers=headers_for(ME))
    assert r.status_code == 200, r.text
    assert r.headers["content-disposition"] == ('attachment; filename="f1-insight-hub-export.json"')
    body: dict[str, Any] = json.loads(r.content)
    assert set(body) == {
        "profile",
        "favorites",
        "notification_prefs",
        "push_subscriptions",
        "fantasy_teams",
        "league_memberships",
        "fantasy_scores",
    }
    assert body["profile"]["email"] == f"{ME}@mail.test"
    assert body["profile"]["name"] == "Me Myself"
    assert [f["ref"] for f in body["favorites"]] == [f"ref-{ME}"]
    assert body["notification_prefs"]["email_enabled"] is True
    assert body["push_subscriptions"] == [
        {
            "endpoint": f"https://push.test/{ME}",
            "created_at": body["push_subscriptions"][0]["created_at"],
        }
    ]
    assert [t["name"] for t in body["fantasy_teams"]] == [f"Team {ME}"]
    assert [m["league_name"] for m in body["league_memberships"]] == ["Shared"]
    assert body["league_memberships"][0]["is_owner"] is False
    assert len(body["fantasy_scores"]) == 1
    raw = r.text
    for leak in (OTHER, "Other Person", f"P256-{ME}", f"AUTH-{ME}"):
        assert leak not in raw


async def test_export_requires_auth(client: AsyncClient, world: Factory) -> None:
    assert (await client.get("/v1/account/export")).status_code == 401


async def test_delete_with_a_forged_reauth_token_is_401(
    client: AsyncClient, world: Factory
) -> None:
    from auth_fixtures import make_token
    from cryptography.hazmat.primitives.asymmetric import rsa

    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    forged = make_token(other_key, sub=ME, reauth="account-delete")
    r = await client.delete("/v1/account", headers={"Authorization": f"Bearer {forged}"})
    assert r.status_code == 401


async def _count(f: Factory, sql: str, **params: object) -> int:
    async with f() as s:
        return int((await s.execute(text(sql), params)).scalar_one())


@pytest.mark.parametrize(
    "make",
    [
        pytest.param(lambda: headers_for(ME), id="session-token"),
        pytest.param(lambda: headers_for(ME, auth_time=int(time.time())), id="fresh-session"),
        pytest.param(lambda: fresh(ME, ttl=-10), id="expired-reauth"),
        pytest.param(lambda: fresh(ME, purpose="password-change"), id="other-purpose"),
        pytest.param(lambda: headers_for(ME, reauth=True), id="non-string-claim"),
    ],
)
async def test_delete_without_a_valid_reauth_token_is_403(
    client: AsyncClient, world: Factory, make: Callable[[], dict[str, str]]
) -> None:
    r = await client.delete("/v1/account", headers=make())
    assert r.status_code == 403
    assert r.json()["code"] == "REAUTH_REQUIRED"
    assert await _count(world, "select count(*) from favorites where user_id = :u", u=ME) == 1


async def test_delete_with_fresh_auth_removes_personal_data_now(
    client: AsyncClient, world: Factory
) -> None:
    r = await client.delete("/v1/account", headers=fresh(ME))
    assert r.status_code == 202, r.text
    assert r.json() == {"status": "pending_deletion"}
    for table in ("favorites", "notification_prefs", "push_subscriptions", "notification_outbox"):
        assert await _count(world, f"select count(*) from {table} where user_id = :u", u=ME) == 0  # noqa: S608
        assert await _count(world, f"select count(*) from {table} where user_id = :u", u=OTHER) == 1  # noqa: S608
    for table in ("session", "account"):  # signed out everywhere, password gone
        rows = f'select count(*) from auth."{table}" where "userId" = :u'  # noqa: S608
        assert await _count(world, rows, u=ME) == 0
        assert await _count(world, rows, u=OTHER) == 1
    assert (
        await _count(
            world,
            "select count(*) from account_deletions where user_id = :u and purged_at is null",
            u=ME,
        )
        == 1
    )
    # Fantasy history waits for the purge job, which anonymises rather than deletes it.
    assert await _count(world, "select count(*) from fantasy_teams where user_id = :u", u=ME) == 1
    # Deleting again (e.g. a retry) is accepted and keeps one marker.
    assert (await client.delete("/v1/account", headers=fresh(ME))).status_code == 202
    assert await _count(world, "select count(*) from account_deletions") == 1


async def test_delete_enqueues_the_purge_job(
    client: AsyncClient, world: Factory, redis_url: str
) -> None:
    assert (await client.delete("/v1/account", headers=fresh(ME))).status_code == 202
    redis = Redis.from_url(redis_url)
    try:
        assert await redis.exists(f"arq:job:account_purge:{ME}")
    finally:
        await redis.aclose()


async def test_delete_is_503_when_redis_is_down_but_the_data_is_already_gone(
    settings: Settings, world: Factory
) -> None:
    app = create_app(settings.model_copy(update={"redis_url": "redis://127.0.0.1:1/0"}))
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
    ):
        app.state.verifier = trusting_verifier()
        r = await c.delete("/v1/account", headers=fresh(ME))
    assert r.status_code == 503
    assert await _count(world, "select count(*) from favorites where user_id = :u", u=ME) == 0
    assert await _count(world, "select count(*) from account_deletions") == 1  # cron sweeps it


async def test_purged_history_never_shows_the_placeholder_id(
    client: AsyncClient, world: Factory
) -> None:
    # The state account_purge leaves (apps/worker; not importable from the api's deps).
    async with world() as s:
        for table, extra in (("fantasy_teams", ", name = 'Former player'"), ("league_members", "")):
            await s.execute(
                text(
                    f"update {table} set user_id = 'deleted:' || md5(user_id){extra}"  # noqa: S608
                    " where user_id = :u"
                ),
                {"u": ME},
            )
        await s.execute(text('delete from auth."user" where id = :u'), {"u": ME})
        league_id = (await s.execute(text("select id from leagues"))).scalar_one()
        await s.commit()
    views = {
        scope: await client.get(
            "/v1/fantasy/leaderboard",
            params={"season": 1997, "scope": scope},
            headers=headers_for(OTHER),
        )
        for scope in ("global", f"league:{league_id}")
    }
    views["export"] = await client.get("/v1/account/export", headers=headers_for(OTHER))
    views["league"] = await client.get(
        f"/v1/fantasy/leagues/{league_id}", headers=headers_for(OTHER)
    )
    for name, r in views.items():
        assert r.status_code == 200, (name, r.text)
        assert "deleted:" not in r.text, name
    teams = [e["team_name"] for e in views["global"].json()["entries"]]
    assert sorted(teams) == ["Former player", f"Team {OTHER}"]
    league = [e["team_name"] for e in views[f"league:{league_id}"].json()["entries"]]
    assert sorted(league) == ["Former player", f"Team {OTHER}"]
    members = views["league"].json()["members"]
    assert {"user_id": None, "team_name": "Former player", "is_owner": False} in [
        {k: m[k] for k in ("user_id", "team_name", "is_owner")} for m in members
    ]


async def test_delete_without_a_queue_leaves_the_purge_to_the_daily_sweep(
    client: AsyncClient, world: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = client._transport.app  # type: ignore[attr-defined]
    off = app.state.settings.model_copy(update={"redis_url": ""})
    monkeypatch.setattr(app.state, "settings", off)
    r = await client.delete("/v1/account", headers=fresh(ME))
    assert r.status_code == 202, r.text
