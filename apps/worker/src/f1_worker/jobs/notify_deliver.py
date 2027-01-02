"""Outbox delivery: claim due rows with SKIP LOCKED, re-check preferences, send, record."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import structlog
from f1_core.notifications.events import Audience, NotificationEvent
from f1_core.notifications.preferences import Prefs, should_send
from f1_core.notifications.render import render
from f1_db.base import utcnow
from f1_db.models import NotificationOutbox, NotificationPrefs, PushSubscription
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from f1_worker.delivery import EmailSender, PushSender, SendError

BACKOFF = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=30), timedelta(hours=2))
MAX_ATTEMPTS = 5
BATCH = 100

log = structlog.get_logger()


@dataclass
class DeliveryStats:
    sent: int = 0
    failed: int = 0
    dropped: int = 0
    retried: int = 0
    deferred: int = 0


def prefs_of(row: NotificationPrefs | None) -> Prefs:
    if row is None:
        return Prefs()
    return Prefs(
        email_enabled=row.email_enabled,
        push_enabled=row.push_enabled,
        topics=row.topics or {},
        timezone=row.timezone,
        quiet_start=row.quiet_start,
        quiet_end=row.quiet_end,
        urgent_override=row.urgent_override,
    )


async def _email_of(s: AsyncSession, user_id: str) -> str | None:
    # Better Auth owns the user table in the auth schema; we only read the address.
    row = await s.execute(
        text('select email, "emailVerified" from auth."user" where id = :id'), {"id": user_id}
    )
    found = row.one_or_none()
    if found is None or not found.email:
        return None
    if found.emailVerified is not True:
        # Sign-up does not verify addresses: never mail one the user has not proven.
        raise _Dropped("email_unverified")
    return str(found.email)


class _Dropped(Exception):
    pass


async def _send_push(
    s: AsyncSession, push: PushSender, user_id: str, payload: dict[str, Any], now: datetime
) -> None:
    subs = list(
        (
            await s.execute(select(PushSubscription).where(PushSubscription.user_id == user_id))
        ).scalars()
    )
    delivered = False
    error: SendError | None = None
    for sub in subs:
        try:
            await push.send(sub, payload)
            sub.last_success_at = now
            delivered = True
        except SendError as exc:
            if exc.gone:  # expired subscription: forget it, keep the other channels going
                await s.execute(delete(PushSubscription).where(PushSubscription.id == sub.id))
            else:
                error = exc
    # shortcut: a retry after a partial success re-sends to the devices that already got it;
    # per-device outbox rows would avoid that if it ever matters.
    if delivered:
        return
    if error is not None:
        raise error
    raise _Dropped("no_subscription")


async def deliver_pending(
    session_factory: async_sessionmaker[AsyncSession],
    email: EmailSender | None,
    push: PushSender | None,
    now: datetime | None = None,
) -> DeliveryStats:
    """None for a channel = not configured (cost-free default): its rows are dropped."""
    now = now or utcnow()
    stats = DeliveryStats()
    async with session_factory() as s:
        due = (
            await s.execute(
                select(NotificationOutbox)
                .where(NotificationOutbox.status == "pending")
                .where(NotificationOutbox.next_attempt_at <= now)
                .order_by(NotificationOutbox.next_attempt_at)
                .limit(BATCH)
                .with_for_update(skip_locked=True)  # concurrent workers never share a row
            )
        ).scalars()
        for row in list(due):
            event = NotificationEvent(
                id=row.event_id,
                type=row.payload_json["type"],
                audience=Audience(),
                data=row.payload_json.get("data", {}),
            )
            # Preferences may have changed since enqueue: unsubscribes win.
            decision = should_send(
                prefs_of(await s.get(NotificationPrefs, row.user_id)), event, row.channel, now
            )
            if decision.defer_until is not None:
                row.next_attempt_at = decision.defer_until
                stats.deferred += 1
                continue
            msg = render(event, row.channel)
            expires = event.data.get("expires_at")
            try:
                if expires and datetime.fromisoformat(expires) <= now:
                    raise _Dropped("too_late")  # waited through quiet hours or an outage
                if not decision.send:
                    raise _Dropped(decision.reason or "not_allowed")
                if row.channel == "email":
                    if email is None:
                        raise _Dropped("email_disabled")
                    address = await _email_of(s, row.user_id)
                    if address is None:
                        raise _Dropped("no_email")
                    row.attempts += 1
                    await email.send(address, row.user_id, event.type, msg)
                else:
                    if push is None:
                        raise _Dropped("push_disabled")
                    row.attempts += 1
                    payload = {"title": msg.subject, "body": msg.body_text, "url": msg.url}
                    await _send_push(s, push, row.user_id, payload, now)
            except _Dropped as exc:
                row.status, row.last_error = "dropped", str(exc)
                stats.dropped += 1
            except Exception as exc:  # SendError, or a sender bug: retry, never lose the row
                row.last_error = str(exc)[:500]
                if getattr(exc, "permanent", False) or row.attempts >= MAX_ATTEMPTS:
                    row.status = "failed"
                    stats.failed += 1
                else:
                    row.next_attempt_at = now + BACKOFF[row.attempts - 1]
                    stats.retried += 1
            else:
                row.status, row.sent_at, row.last_error = "sent", now, None
                stats.sent += 1
        await s.commit()
    if stats.sent or stats.failed or stats.retried:
        log.info("notifications_delivered", **stats.__dict__)
    return stats
