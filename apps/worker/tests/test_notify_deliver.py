import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, time, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import respx
from f1_core.notifications.preferences import verify_unsubscribe
from f1_core.notifications.render import RenderedMessage
from f1_db.models import NotificationOutbox, NotificationPrefs, PushSubscription
from f1_worker.delivery import SendError
from f1_worker.delivery.email_resend import ResendEmailSender
from f1_worker.delivery.webpush import WebPushSender
from f1_worker.jobs.notify_deliver import deliver_pending
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

NOW = datetime(2025, 6, 1, 12, 0, tzinfo=UTC)
SECRET = "throwaway-test-secret"  # noqa: S105
TOPICS = {"race_results": True}


class FakeEmail:
    def __init__(self, fail: list[SendError] | None = None, delay: float = 0) -> None:
        self.sent: list[tuple[str, str, str, str]] = []
        self.fail = fail or []
        self.delay = delay

    async def send(self, to: str, user_id: str, topic: str, msg: RenderedMessage) -> None:
        await asyncio.sleep(self.delay)
        if self.fail:
            raise self.fail.pop(0)
        self.sent.append((to, user_id, topic, msg.subject))


class FakePush:
    def __init__(self, gone: set[str] | None = None) -> None:
        self.sent: list[tuple[str, dict[str, Any]]] = []
        self.gone = gone or set()

    async def send(self, sub: PushSubscription, payload: dict[str, Any]) -> None:
        if sub.endpoint in self.gone:
            raise SendError("http 410", gone=True)
        self.sent.append((sub.endpoint, payload))


@pytest.fixture
async def sf(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    async with session_factory() as s:
        await s.execute(
            text("truncate notification_outbox, notification_prefs, push_subscriptions")
        )
        # Better Auth owns auth."user" in real deployments; tests create the columns we read.
        await s.execute(
            text('create table if not exists auth."user" (id text primary key, email text)')
        )
        await s.execute(
            text(
                'alter table auth."user" add column if not exists "emailVerified" boolean'
                " not null default false"
            )
        )
        await s.execute(text('truncate auth."user"'))
        await s.execute(
            text(
                'insert into auth."user" (id, email, "emailVerified") values'
                " ('u1', 'u1@example.com', true), ('u2', 'u2@example.com', true),"
                " ('u3', 'u3@example.com', false)"
            )
        )
        await s.commit()
    yield session_factory


async def setup_user(
    sf: async_sessionmaker[AsyncSession], user_id: str = "u1", **prefs: Any
) -> None:
    async with sf() as s:
        s.add(
            NotificationPrefs(
                user_id=user_id,
                **{"email_enabled": True, "push_enabled": True, "topics": TOPICS, **prefs},
            )
        )
        await s.commit()


async def queue(
    sf: async_sessionmaker[AsyncSession],
    user_id: str = "u1",
    channel: str = "email",
    event: str = "race_results:2025:8",
) -> None:
    async with sf() as s:
        s.add(
            NotificationOutbox(
                user_id=user_id,
                event_id=event,
                channel=channel,
                payload_json={"type": "race_results", "data": {"race_name": "Monaco GP"}},
                next_attempt_at=NOW,
            )
        )
        await s.commit()


async def rows(sf: async_sessionmaker[AsyncSession]) -> list[NotificationOutbox]:
    async with sf() as s:
        q = select(NotificationOutbox).order_by(NotificationOutbox.channel)
        return list((await s.execute(q)).scalars())


async def test_deliver_marks_sent_and_is_not_resent(sf: async_sessionmaker[AsyncSession]) -> None:
    await setup_user(sf)
    await queue(sf)
    email = FakeEmail()
    stats = await deliver_pending(sf, email, FakePush(), now=NOW)
    assert stats.sent == 1
    assert email.sent == [("u1@example.com", "u1", "race_results", "Results: Monaco GP")]
    [row] = await rows(sf)
    assert row.status == "sent" and row.sent_at == NOW and row.attempts == 1
    assert (await deliver_pending(sf, email, FakePush(), now=NOW + timedelta(hours=1))).sent == 0
    assert len(email.sent) == 1


async def test_unverified_email_is_never_sent(sf: async_sessionmaker[AsyncSession]) -> None:
    await setup_user(sf, user_id="u3")
    await queue(sf, user_id="u3")
    email = FakeEmail()
    stats = await deliver_pending(sf, email, FakePush(), now=NOW)
    assert stats.dropped == 1 and email.sent == []
    [row] = await rows(sf)
    assert (row.status, row.last_error) == ("dropped", "email_unverified")


async def test_user_unsubscribes_after_enqueue_is_dropped_at_send(
    sf: async_sessionmaker[AsyncSession],
) -> None:
    await setup_user(sf, topics={"race_results": False})
    await queue(sf)
    email = FakeEmail()
    stats = await deliver_pending(sf, email, FakePush(), now=NOW)
    assert stats.dropped == 1 and email.sent == []
    [row] = await rows(sf)
    assert (row.status, row.last_error) == ("dropped", "topic_off")


async def test_quiet_hours_at_send_time_defer(sf: async_sessionmaker[AsyncSession]) -> None:
    await setup_user(sf, quiet_start=time(11, 0), quiet_end=time(13, 0))
    await queue(sf)
    email = FakeEmail()
    await deliver_pending(sf, email, FakePush(), now=NOW)
    [row] = await rows(sf)
    assert row.status == "pending" and row.next_attempt_at == NOW.replace(hour=13)
    await deliver_pending(sf, email, FakePush(), now=NOW.replace(hour=13))
    assert len(email.sent) == 1


@pytest.mark.parametrize("topic", ["fantasy_lock_reminder", "session_starting"])
async def test_nothing_is_announced_after_it_happened(
    sf: async_sessionmaker[AsyncSession], topic: str
) -> None:
    await setup_user(sf, topics={topic: True})
    for event, minutes in (("early", 5), ("late", -5)):
        async with sf() as s:
            at = (NOW + timedelta(minutes=minutes)).isoformat()
            payload = {"type": topic, "data": {"expires_at": at}}
            s.add(
                NotificationOutbox(
                    user_id="u1",
                    event_id=event,
                    channel="email",
                    payload_json=payload,
                    next_attempt_at=NOW,
                )
            )
            await s.commit()
    await deliver_pending(sf, FakeEmail(), FakePush(), now=NOW)
    assert {r.event_id: (r.status, r.last_error) for r in await rows(sf)} == {
        "early": ("sent", None),
        "late": ("dropped", "too_late"),
    }


async def test_push_410_deletes_subscription_and_other_channel_still_sends(
    sf: async_sessionmaker[AsyncSession],
) -> None:
    await setup_user(sf)
    async with sf() as s:
        s.add(
            PushSubscription(
                user_id="u1", endpoint="https://fcm.googleapis.com/a", p256dh="k", auth="a"
            )
        )
        s.add(
            PushSubscription(
                user_id="u1", endpoint="https://fcm.googleapis.com/b", p256dh="k", auth="a"
            )
        )
        await s.commit()
    await queue(sf, channel="email")
    await queue(sf, channel="push")
    email, push = FakeEmail(), FakePush(gone={"https://fcm.googleapis.com/a"})
    stats = await deliver_pending(sf, email, push, now=NOW)
    assert stats.sent == 2
    assert [e for e, _ in push.sent] == ["https://fcm.googleapis.com/b"]
    assert push.sent[0][1] == {
        "title": "Results: Monaco GP",
        "body": "Results for Monaco GP are in.",
        "url": "/races//",
    }
    async with sf() as s:
        subs = (await s.execute(select(PushSubscription.endpoint))).scalars().all()
    assert subs == ["https://fcm.googleapis.com/b"]
    # all subscriptions gone -> nothing to send to: dropped, not retried
    push.gone.add("https://fcm.googleapis.com/b")
    await queue(sf, channel="push", event="race_results:2025:9")
    assert (await deliver_pending(sf, email, push, now=NOW)).dropped == 1


async def test_transient_failure_backs_off_and_eventually_fails_after_5_attempts(
    sf: async_sessionmaker[AsyncSession],
) -> None:
    await setup_user(sf)
    await queue(sf)
    email = FakeEmail(fail=[SendError("http 503") for _ in range(5)])
    t = NOW
    expected_gaps = [1, 5, 30, 120]
    for gap in expected_gaps:
        await deliver_pending(sf, email, FakePush(), now=t)
        [row] = await rows(sf)
        assert row.status == "pending" and row.next_attempt_at == t + timedelta(minutes=gap)
        assert (await deliver_pending(sf, email, FakePush(), now=t)).sent == 0  # not due yet
        t = row.next_attempt_at
    await deliver_pending(sf, email, FakePush(), now=t)
    [row] = await rows(sf)
    assert (row.status, row.attempts) == ("failed", 5)
    assert row.last_error == "http 503"


async def test_permanent_failure_fails_without_retry(sf: async_sessionmaker[AsyncSession]) -> None:
    await setup_user(sf)
    await queue(sf)
    email = FakeEmail(fail=[SendError("http 422", permanent=True)])
    stats = await deliver_pending(sf, email, FakePush(), now=NOW)
    assert stats.failed == 1
    [row] = await rows(sf)
    assert (row.status, row.attempts) == ("failed", 1)


async def test_disabled_channel_senders_drop(sf: async_sessionmaker[AsyncSession]) -> None:
    await setup_user(sf)
    await queue(sf, channel="email")
    await queue(sf, channel="push")
    stats = await deliver_pending(sf, None, None, now=NOW)
    assert stats.dropped == 2
    assert {r.last_error for r in await rows(sf)} == {"email_disabled", "push_disabled"}


async def test_two_workers_never_send_same_row(sf: async_sessionmaker[AsyncSession]) -> None:
    for u in ("u1", "u2"):
        await setup_user(sf, user_id=u)
    for i in range(10):
        await queue(sf, user_id="u1" if i % 2 else "u2", event=f"race_results:2025:{i}")
    email = FakeEmail(delay=0.01)
    a, b = await asyncio.gather(
        deliver_pending(sf, email, FakePush(), now=NOW),
        deliver_pending(sf, email, FakePush(), now=NOW),
    )
    assert a.sent + b.sent == 10
    assert len(email.sent) == 10
    assert all(r.status == "sent" for r in await rows(sf))


@respx.mock
async def test_email_contains_unsubscribe_link_and_list_unsubscribe_header() -> None:
    route = respx.post(ResendEmailSender.URL).mock(
        return_value=httpx.Response(200, json={"id": "x"})
    )
    sender = ResendEmailSender(
        api_key="re_test_dummy",
        sender="F1 Insight Hub <notify@example.com>",
        unsubscribe_secret=SECRET,
        web_base_url="https://app.example.com",
        api_base_url="https://api.example.com",
    )
    msg = RenderedMessage(
        "Results: <b>GP</b>", "Body <i>", "<p>Body &lt;i&gt;</p>", "/races/2025/8"
    )
    await sender.send("u1@example.com", "u1", "race_results", msg)
    req = route.calls[0].request
    assert req.headers["authorization"] == "Bearer re_test_dummy"
    body = json.loads(req.content)
    assert body["to"] == ["u1@example.com"] and body["subject"] == "Results: <b>GP</b>"
    one_click = body["headers"]["List-Unsubscribe"].strip("<>")
    assert body["headers"]["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert one_click.startswith("https://api.example.com/v1/notifications/unsubscribe?token=")
    token = parse_qs(urlsplit(one_click).query)["token"][0]
    assert verify_unsubscribe(token, SECRET) == ("u1", "race_results")
    assert "https://app.example.com/unsubscribe?token=" in body["html"]
    assert "https://app.example.com/races/2025/8" in body["html"]
    assert "<i>" not in body["html"]
    assert "Unsubscribe: https://app.example.com/unsubscribe?token=" in body["text"]


@respx.mock
@pytest.mark.parametrize(
    ("status", "permanent"), [(422, True), (403, True), (429, False), (500, False)]
)
async def test_resend_errors_classified(status: int, permanent: bool) -> None:
    respx.post(ResendEmailSender.URL).mock(return_value=httpx.Response(status))
    sender = ResendEmailSender("k", "a@example.com", SECRET, "https://w", "https://a")
    with pytest.raises(SendError) as err:
        await sender.send("u@example.com", "u", "race_results", RenderedMessage("s", "b", "b", "/"))
    assert err.value.permanent is permanent


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://fcm.googleapis.com\\@evil.internal/x",
        "https://user@fcm.googleapis.com/x",
        "https://127.0.0.1/x",
        "https://fcm.googleapis.com:8443/x",
        "https://evil.com/fcm.googleapis.com",
    ],
)
async def test_webpush_refuses_disallowed_endpoint_without_network(endpoint: str) -> None:
    sender = WebPushSender("unused-key", "mailto:ops@example.com")
    sub = PushSubscription(user_id="u1", endpoint=endpoint, p256dh="k", auth="a")
    with pytest.raises(SendError) as err:
        await sender.send(sub, {"title": "t"})
    assert err.value.permanent and not err.value.gone  # failed, no retry, row kept for audit
