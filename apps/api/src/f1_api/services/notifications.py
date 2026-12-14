from datetime import time

from f1_core.notifications.events import EVENT_TYPES
from f1_db.base import utcnow
from f1_db.models import NotificationPrefs, PushSubscription
from sqlalchemy import delete, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from f1_api.schemas.notifications import NotificationPrefsIn, PushSubscribe

MAX_PUSH_SUBSCRIPTIONS = 5


class PushLimitError(Exception):
    pass


def _hhmm(t: time | None) -> str | None:
    return t.strftime("%H:%M") if t else None


def _time(v: str | None) -> time | None:
    return time.fromisoformat(v) if v else None


class NotificationsService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def email_verified(self, user_id: str) -> bool:
        # Better Auth owns auth."user"; sign-up does not verify addresses, so only a
        # verified address may receive email.
        row = await self.session.execute(
            text('select "emailVerified" from auth."user" where id = :id'), {"id": user_id}
        )
        return row.scalar_one_or_none() is True

    async def get_prefs(self, user_id: str) -> NotificationPrefsIn:
        row = await self.session.get(NotificationPrefs, user_id)
        if row is None:
            return NotificationPrefsIn(
                email_enabled=False,
                push_enabled=False,
                topics=dict.fromkeys(EVENT_TYPES, False),
                timezone="UTC",
                quiet_start=None,
                quiet_end=None,
                urgent_override=False,
            )
        return NotificationPrefsIn(
            email_enabled=row.email_enabled,
            push_enabled=row.push_enabled,
            topics={t: bool(row.topics.get(t, False)) for t in EVENT_TYPES},
            timezone=row.timezone,
            quiet_start=_hhmm(row.quiet_start),
            quiet_end=_hhmm(row.quiet_end),
            urgent_override=row.urgent_override,
        )

    async def put_prefs(self, user_id: str, p: NotificationPrefsIn) -> None:
        values = {
            "email_enabled": p.email_enabled,
            "push_enabled": p.push_enabled,
            "topics": {t: bool(p.topics.get(t, False)) for t in EVENT_TYPES},
            "timezone": p.timezone,
            "quiet_start": _time(p.quiet_start),
            "quiet_end": _time(p.quiet_end),
            "urgent_override": p.urgent_override,
            "updated_at": utcnow(),
        }
        await self.session.execute(
            insert(NotificationPrefs)
            .values(user_id=user_id, **values)
            .on_conflict_do_update(index_elements=["user_id"], set_=values)
        )
        await self.session.commit()

    async def disable_topic(self, user_id: str, topic: str) -> None:
        """Sets one topic off, leaving the others untouched; creates the row if missing."""
        stmt = insert(NotificationPrefs).values(user_id=user_id, topics={topic: False})
        await self.session.execute(
            stmt.on_conflict_do_update(
                index_elements=["user_id"],
                set_={
                    "topics": NotificationPrefs.topics.op("||")(stmt.excluded.topics),
                    "updated_at": utcnow(),
                },
            )
        )
        await self.session.commit()

    async def subscribe(self, user_id: str, body: PushSubscribe) -> None:
        # Serialise count-then-upsert per user so concurrent subscribes cannot pass the cap.
        await self.session.execute(
            select(func.pg_advisory_xact_lock(func.hashtext("push:" + user_id)))
        )
        others = await self.session.scalar(
            select(func.count())
            .select_from(PushSubscription)
            .where(PushSubscription.user_id == user_id, PushSubscription.endpoint != body.endpoint)
        )
        if (others or 0) >= MAX_PUSH_SUBSCRIPTIONS:
            raise PushLimitError
        keys = {"user_id": user_id, "p256dh": body.keys.p256dh, "auth": body.keys.auth}
        # A browser endpoint belongs to whoever last subscribed on that device.
        await self.session.execute(
            insert(PushSubscription)
            .values(endpoint=body.endpoint, **keys)
            .on_conflict_do_update(index_elements=["endpoint"], set_=keys)
        )
        await self.session.commit()

    async def unsubscribe(self, user_id: str, endpoint: str) -> None:
        await self.session.execute(
            delete(PushSubscription).where(
                PushSubscription.user_id == user_id, PushSubscription.endpoint == endpoint
            )
        )
        await self.session.commit()
