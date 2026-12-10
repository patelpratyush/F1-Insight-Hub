from datetime import datetime, time
from typing import Any

from sqlalchemy import DateTime, Index, Time, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from f1_db.base import Base, IdMixin, utcnow


class NotificationPrefs(Base):
    """No row = everything off. user_id is the Better Auth user id (no FK across schemas)."""

    __tablename__ = "notification_prefs"
    user_id: Mapped[str] = mapped_column(primary_key=True)
    email_enabled: Mapped[bool] = mapped_column(default=False)
    push_enabled: Mapped[bool] = mapped_column(default=False)
    topics: Mapped[dict[str, bool]] = mapped_column(JSONB, default=dict)
    timezone: Mapped[str] = mapped_column(default="UTC")
    quiet_start: Mapped[time | None] = mapped_column(Time)
    quiet_end: Mapped[time | None] = mapped_column(Time)
    urgent_override: Mapped[bool] = mapped_column(default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class PushSubscription(IdMixin, Base):
    __tablename__ = "push_subscriptions"
    user_id: Mapped[str] = mapped_column(index=True)
    endpoint: Mapped[str] = mapped_column(unique=True)
    p256dh: Mapped[str]
    auth: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NotificationOutbox(IdMixin, Base):
    """At-least-once delivery; (user_id, event_id, channel) is the idempotency key."""

    __tablename__ = "notification_outbox"
    __table_args__ = (
        UniqueConstraint("user_id", "event_id", "channel"),
        Index("ix_notification_outbox_status_next", "status", "next_attempt_at"),
    )
    user_id: Mapped[str]
    event_id: Mapped[str]
    channel: Mapped[str]  # email | push
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(default="pending")  # pending sent failed dropped
    attempts: Mapped[int] = mapped_column(default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None]
