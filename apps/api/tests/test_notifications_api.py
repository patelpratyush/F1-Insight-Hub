import secrets
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from asgi_lifespan import LifespanManager
from auth_fixtures import trusting_verifier
from f1_api.config import Settings
from f1_api.main import create_app
from f1_core.notifications.events import EVENT_TYPES
from f1_core.notifications.preferences import sign_unsubscribe
from f1_db.session import make_engine, make_session_factory
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

Headers = Callable[[str], dict[str, str]]
SECRET = secrets.token_urlsafe(32)  # throwaway
VAPID = "BTestPublicKey_" + secrets.token_urlsafe(16)
FORM = {"content-type": "application/x-www-form-urlencoded"}


async def _sql(pg_url: str, query: str, **params: Any) -> list[Any]:
    engine = make_engine(pg_url)
    async with make_session_factory(engine)() as s:
        result = await s.execute(text(query), params)
        rows = list(result) if query.startswith("select") else []
        await s.commit()
    await engine.dispose()
    return rows


@pytest.fixture
async def clean(pg_url: str) -> None:
    await _sql(pg_url, "truncate notification_prefs, push_subscriptions")
    # Better Auth owns auth."user" in production; tests create the columns we read.
    await _sql(
        pg_url,
        'create table if not exists auth."user" (id text primary key, name text, email text)',
    )
    await _sql(
        pg_url,
        'alter table auth."user" add column if not exists "emailVerified" boolean'
        " not null default false",
    )
    await _sql(pg_url, "delete from auth.\"user\" where id in ('u1', 'u2', 'u3')")
    await _sql(
        pg_url,
        'insert into auth."user" (id, email, "emailVerified") values'
        " ('u1', 'u1@example.com', true), ('u2', 'u2@example.com', true),"
        " ('u3', 'u3@example.com', false)",
    )


@pytest.fixture
async def nclient(settings: Settings, clean: None) -> AsyncIterator[AsyncClient]:
    """`client` with notification secrets configured."""
    cfg = settings.model_copy(
        update={
            "vapid_public_key": VAPID,
            "unsubscribe_secret": SECRET,
            "email_provider": "resend",
            "push_extra_hosts": ["push.e2e.test"],
        }
    )
    app = create_app(cfg)
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
    ):
        app.state.verifier = trusting_verifier()  # accepts auth_fixtures tokens
        yield c


def prefs_body(**over: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "email_enabled": True,
        "push_enabled": False,
        "topics": {"race_results": True, "session_starting": True},
        "timezone": "Europe/London",
        "quiet_start": "22:00",
        "quiet_end": "07:30",
        "urgent_override": True,
    }
    return body | over


def sub(endpoint: str, p256dh: str = "BKey-1_x", auth: str = "auth_1") -> dict[str, Any]:
    return {"endpoint": endpoint, "keys": {"p256dh": p256dh, "auth": auth}}


def fcm(i: object) -> str:
    return f"https://fcm.googleapis.com/fcm/send/ep{i}"


async def test_auth_routes_require_auth(nclient: AsyncClient) -> None:
    assert (await nclient.get("/v1/notifications/prefs")).status_code == 401
    assert (await nclient.put("/v1/notifications/prefs", json=prefs_body())).status_code == 401
    r = await nclient.post("/v1/notifications/push/subscribe", json=sub(fcm(1)))
    assert r.status_code == 401
    r = await nclient.request(
        "DELETE", "/v1/notifications/push/subscribe", json={"endpoint": fcm(1)}
    )
    assert r.status_code == 401


async def test_defaults_when_no_row_are_all_off(
    nclient: AsyncClient, user_headers: Headers
) -> None:
    r = await nclient.get("/v1/notifications/prefs", headers=user_headers("u1"))
    assert r.status_code == 200
    assert r.json() == {
        "email_enabled": False,
        "push_enabled": False,
        "topics": dict.fromkeys(EVENT_TYPES, False),
        "timezone": "UTC",
        "quiet_start": None,
        "quiet_end": None,
        "urgent_override": False,
        "email_available": True,
        "push_available": True,
    }


async def test_email_unavailable_until_the_address_is_verified(
    nclient: AsyncClient, user_headers: Headers
) -> None:
    # Sign-up does not verify addresses: email goes only to verified ones.
    unverified = await nclient.get("/v1/notifications/prefs", headers=user_headers("u3"))
    assert unverified.json()["email_available"] is False
    unknown = await nclient.get("/v1/notifications/prefs", headers=user_headers("nobody"))
    assert unknown.json()["email_available"] is False
    verified = await nclient.get("/v1/notifications/prefs", headers=user_headers("u1"))
    assert verified.json()["email_available"] is True


async def test_availability_off_when_unconfigured(
    client: AsyncClient, user_headers: Headers, clean: None
) -> None:
    body = (await client.get("/v1/notifications/prefs", headers=user_headers("u1"))).json()
    assert body["email_available"] is False
    assert body["push_available"] is False


async def test_put_round_trips_and_is_per_user(nclient: AsyncClient, user_headers: Headers) -> None:
    h1 = user_headers("u1")
    r = await nclient.put("/v1/notifications/prefs", headers=h1, json=prefs_body())
    assert r.status_code == 200
    expected = prefs_body(
        topics=dict.fromkeys(EVENT_TYPES, False) | {"race_results": True, "session_starting": True}
    ) | {"email_available": True, "push_available": True}
    assert r.json() == expected
    assert (await nclient.get("/v1/notifications/prefs", headers=h1)).json() == expected
    # full replace
    r = await nclient.put(
        "/v1/notifications/prefs",
        headers=h1,
        json=prefs_body(topics={}, quiet_start=None, quiet_end=None),
    )
    assert r.json()["topics"] == dict.fromkeys(EVENT_TYPES, False)
    assert r.json()["quiet_start"] is None
    other = (await nclient.get("/v1/notifications/prefs", headers=user_headers("u2"))).json()
    assert other["email_enabled"] is False
    assert other["timezone"] == "UTC"


@pytest.mark.parametrize(
    "over",
    [
        {"timezone": "Mars/Olympus"},
        {"timezone": ""},
        {"quiet_start": "24:00"},
        {"quiet_start": "7:30"},
        {"quiet_end": "07:60"},
        {"quiet_start": "07:30:00"},
        {"quiet_end": None},
        {"topics": {"race_results": True, "marketing": True}},
    ],
)
async def test_invalid_prefs_are_422(
    nclient: AsyncClient, user_headers: Headers, over: dict[str, Any]
) -> None:
    r = await nclient.put(
        "/v1/notifications/prefs", headers=user_headers("u1"), json=prefs_body(**over)
    )
    assert r.status_code == 422
    assert r.headers["content-type"].startswith("application/problem+json")


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/fcm/send/x",
        "javascript:alert(1)",
        "https:///nohost",
        "https://evil.example.com/push",
        "https://fcm.googleapis.com.evil.com/x",
        "https://169.254.169.254/latest",
        "https://fcm.googleapis.com/" + "a" * 2048,
        # parser differentials (SSRF): rejected outright
        "https://fcm.googleapis.com\\@evil.internal/x",
        "https://user@fcm.googleapis.com/x",
        "https://fcm.googleapis.com%2f@evil/x",
        "https://127.0.0.1/x",
        "https://fcm.googleapis.com:8443/x",
    ],
)
async def test_bad_endpoint_is_422(
    nclient: AsyncClient, user_headers: Headers, endpoint: str
) -> None:
    r = await nclient.post(
        "/v1/notifications/push/subscribe", headers=user_headers("u1"), json=sub(endpoint)
    )
    assert r.status_code == 422


@pytest.mark.parametrize(
    "keys", [{"p256dh": "", "auth": "a"}, {"p256dh": "a+b/c", "auth": "a"}, {"p256dh": "a" * 257}]
)
async def test_bad_keys_are_422(
    nclient: AsyncClient, user_headers: Headers, keys: dict[str, str]
) -> None:
    body = {"endpoint": fcm(1), "keys": {"auth": "a"} | keys}
    r = await nclient.post(
        "/v1/notifications/push/subscribe", headers=user_headers("u1"), json=body
    )
    assert r.status_code == 422


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://web.push.apple.com/abc",
        "https://wns2-par02p.notify.windows.com/w/?token=x",
        "https://updates.push.services.mozilla.com/wpush/v2/x",
        "https://push.e2e.test/sub/1",  # push_extra_hosts
    ],
)
async def test_known_push_hosts_are_accepted(
    nclient: AsyncClient, user_headers: Headers, endpoint: str
) -> None:
    r = await nclient.post(
        "/v1/notifications/push/subscribe", headers=user_headers("u1"), json=sub(endpoint)
    )
    assert r.status_code == 204


async def test_endpoint_is_stored_canonical_and_unsubscribe_matches(
    nclient: AsyncClient, user_headers: Headers, pg_url: str
) -> None:
    url = "/v1/notifications/push/subscribe"
    h = user_headers("u1")
    raw = "https://FCM.googleapis.com:443/fcm/send/AbC#frag"
    assert (await nclient.post(url, headers=h, json=sub(raw))).status_code == 204
    rows = await _sql(pg_url, "select endpoint from push_subscriptions")
    assert [tuple(x) for x in rows] == [("https://fcm.googleapis.com/fcm/send/AbC",)]
    assert (
        await nclient.request("DELETE", url, headers=h, json={"endpoint": raw})
    ).status_code == 204
    assert await _sql(pg_url, "select endpoint from push_subscriptions") == []


async def test_subscribe_is_idempotent_and_moves_between_users(
    nclient: AsyncClient, user_headers: Headers, pg_url: str
) -> None:
    url = "/v1/notifications/push/subscribe"
    h1 = user_headers("u1")
    assert (await nclient.post(url, headers=h1, json=sub(fcm(1)))).status_code == 204
    r = await nclient.post(url, headers=h1, json=sub(fcm(1), p256dh="NewKey", auth="NewAuth"))
    assert r.status_code == 204
    rows = await _sql(pg_url, "select user_id, p256dh, auth from push_subscriptions")
    assert [tuple(x) for x in rows] == [("u1", "NewKey", "NewAuth")]
    # same browser endpoint subscribed by another user on that device: it moves
    assert (
        await nclient.post(url, headers=user_headers("u2"), json=sub(fcm(1)))
    ).status_code == 204
    rows = await _sql(pg_url, "select user_id from push_subscriptions")
    assert [tuple(x) for x in rows] == [("u2",)]


async def test_sixth_subscription_is_409_and_resubscribe_at_cap_is_ok(
    nclient: AsyncClient, user_headers: Headers, pg_url: str
) -> None:
    url = "/v1/notifications/push/subscribe"
    h = user_headers("u1")
    for i in range(5):
        assert (await nclient.post(url, headers=h, json=sub(fcm(i)))).status_code == 204
    r = await nclient.post(url, headers=h, json=sub(fcm(5)))
    assert r.status_code == 409
    assert r.headers["content-type"].startswith("application/problem+json")
    assert (await nclient.post(url, headers=h, json=sub(fcm(2), auth="x"))).status_code == 204
    rows = await _sql(pg_url, "select count(*) from push_subscriptions where user_id = 'u1'")
    assert rows[0][0] == 5


async def test_delete_removes_only_own(
    nclient: AsyncClient, user_headers: Headers, pg_url: str
) -> None:
    url = "/v1/notifications/push/subscribe"
    await nclient.post(url, headers=user_headers("u1"), json=sub(fcm(1)))
    await nclient.post(url, headers=user_headers("u2"), json=sub(fcm(2)))
    r = await nclient.request("DELETE", url, headers=user_headers("u2"), json={"endpoint": fcm(1)})
    assert r.status_code == 204
    r = await nclient.request("DELETE", url, headers=user_headers("u2"), json={"endpoint": fcm(2)})
    assert r.status_code == 204
    r = await nclient.request("DELETE", url, headers=user_headers("u2"), json={"endpoint": fcm(9)})
    assert r.status_code == 204
    rows = await _sql(pg_url, "select user_id, endpoint from push_subscriptions")
    assert [tuple(x) for x in rows] == [("u1", fcm(1))]


async def test_vapid_key(nclient: AsyncClient, client: AsyncClient) -> None:
    assert (await nclient.get("/v1/notifications/vapid-key")).json() == {"public_key": VAPID}
    r = await client.get("/v1/notifications/vapid-key")
    assert r.status_code == 200
    assert r.json() == {"public_key": None}


GENERIC = {"detail": "If the link was valid, you are unsubscribed."}


async def _topics(c: AsyncClient, h: dict[str, str]) -> dict[str, bool]:
    topics: dict[str, bool] = (await c.get("/v1/notifications/prefs", headers=h)).json()["topics"]
    return topics


async def test_unsubscribe_disables_only_named_topic(
    nclient: AsyncClient, user_headers: Headers
) -> None:
    h = user_headers("u1")
    all_on = dict.fromkeys(EVENT_TYPES, True)
    await nclient.put("/v1/notifications/prefs", headers=h, json=prefs_body(topics=all_on))
    await nclient.put(
        "/v1/notifications/prefs", headers=user_headers("u2"), json=prefs_body(topics=all_on)
    )
    token = sign_unsubscribe("u1", "race_results", SECRET)
    r = await nclient.post("/v1/notifications/unsubscribe", content=f"token={token}", headers=FORM)
    assert r.status_code == 200
    assert r.json() == GENERIC
    assert await _topics(nclient, h) == all_on | {"race_results": False}
    assert await _topics(nclient, user_headers("u2")) == all_on
    # query-string variant
    token = sign_unsubscribe("u1", "fantasy_scored", SECRET)
    r = await nclient.post("/v1/notifications/unsubscribe", params={"token": token})
    assert r.json() == GENERIC
    assert (await _topics(nclient, h))["fantasy_scored"] is False


async def test_unsubscribe_without_prefs_row_creates_one(nclient: AsyncClient, pg_url: str) -> None:
    token = sign_unsubscribe("u9", "race_results", SECRET)
    r = await nclient.post("/v1/notifications/unsubscribe", content=f"token={token}", headers=FORM)
    assert r.json() == GENERIC
    rows = await _sql(pg_url, "select topics from notification_prefs where user_id = 'u9'")
    assert rows[0][0] == {"race_results": False}


async def test_bad_unsubscribe_tokens_return_200_and_change_nothing(
    nclient: AsyncClient, client: AsyncClient, user_headers: Headers
) -> None:
    h = user_headers("u1")
    all_on = dict.fromkeys(EVENT_TYPES, True)
    await nclient.put("/v1/notifications/prefs", headers=h, json=prefs_body(topics=all_on))
    good = sign_unsubscribe("u1", "race_results", SECRET)
    tampered = good[:-2] + ("AA" if not good.endswith("AA") else "BB")
    expired = sign_unsubscribe(
        "u1", "race_results", SECRET, now=datetime.now(UTC) - timedelta(days=91)
    )
    wrong_key = sign_unsubscribe("u1", "race_results", "other-secret")
    for body in [
        f"token={tampered}",
        f"token={expired}",
        f"token={wrong_key}",
        "token=garbage",
        "token=%ff%fe",
        "",
        "not a form",
    ]:
        r = await nclient.post("/v1/notifications/unsubscribe", content=body, headers=FORM)
        assert (r.status_code, r.json()) == (200, GENERIC)
    r = await nclient.post("/v1/notifications/unsubscribe", params={"token": "x" * 10_000})
    assert (r.status_code, r.json()) == (200, GENERIC)
    # secret unset: a correctly signed token does nothing
    r = await client.post("/v1/notifications/unsubscribe", content=f"token={good}", headers=FORM)
    assert (r.status_code, r.json()) == (200, GENERIC)
    assert await _topics(nclient, h) == all_on
