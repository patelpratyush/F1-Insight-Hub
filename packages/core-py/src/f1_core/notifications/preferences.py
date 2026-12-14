"""Per-user notification decisions and stateless one-click unsubscribe tokens."""

import base64
import binascii
import hashlib
import hmac
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from f1_core.notifications.events import NotificationEvent

URGENT_TYPES = frozenset({"fantasy_lock_reminder"})
UNSUBSCRIBE_TTL = timedelta(days=90)


@dataclass(frozen=True)
class Prefs:
    """Everything off by default: notifications are opt-in per channel and per topic."""

    email_enabled: bool = False
    push_enabled: bool = False
    topics: Mapping[str, bool] = field(default_factory=dict)
    timezone: str = "UTC"
    quiet_start: time | None = None
    quiet_end: time | None = None
    urgent_override: bool = False


@dataclass(frozen=True)
class Decision:
    send: bool
    reason: str | None = None
    defer_until: datetime | None = None  # set for quiet hours: retry when the window ends


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def quiet_until(prefs: Prefs, now_utc: datetime) -> datetime | None:
    """End of the current quiet window in UTC, or None when not in one. Windows may wrap
    midnight (22:00-07:00); start == end means no quiet hours."""
    start, end = prefs.quiet_start, prefs.quiet_end
    if start is None or end is None or start == end:
        return None
    local = now_utc.astimezone(_zone(prefs.timezone))
    t = local.time().replace(tzinfo=None)
    inside = start <= t < end if start < end else (t >= start or t < end)
    if not inside:
        return None
    end_day = local.date() if t < end else local.date() + timedelta(days=1)
    return datetime.combine(end_day, end, tzinfo=local.tzinfo).astimezone(UTC)


def should_send(
    prefs: Prefs, event: NotificationEvent, channel: str, now_utc: datetime
) -> Decision:
    enabled = prefs.email_enabled if channel == "email" else prefs.push_enabled
    if not enabled:
        return Decision(False, "channel_off")
    if not prefs.topics.get(event.type, False):
        return Decision(False, "topic_off")
    if event.type in URGENT_TYPES and prefs.urgent_override:
        return Decision(True)
    until = quiet_until(prefs, now_utc)
    if until is not None:
        return Decision(False, "quiet_hours", until)
    return Decision(True)


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _mac(body: str, secret: str) -> bytes:
    return hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest()


def sign_unsubscribe(user_id: str, topic: str, secret: str, now: datetime | None = None) -> str:
    if not secret:
        raise ValueError("unsubscribe secret is not configured")
    exp = int(((now or datetime.now(UTC)) + UNSUBSCRIBE_TTL).timestamp())
    body = _b64(json.dumps({"u": user_id, "t": topic, "e": exp}, separators=(",", ":")).encode())
    return f"{body}.{_b64(_mac(body, secret))}"


def verify_unsubscribe(
    token: str, secret: str, now: datetime | None = None
) -> tuple[str, str] | None:
    if not secret:
        return None
    body, sep, sig = token.partition(".")
    if not sep or "." in sig:
        return None
    try:
        if not hmac.compare_digest(_unb64(sig), _mac(body, secret)):
            return None
        claims = json.loads(_unb64(body))
        user_id, topic, exp = str(claims["u"]), str(claims["t"]), int(claims["e"])
    except (binascii.Error, ValueError, KeyError, TypeError):
        return None
    if (now or datetime.now(UTC)).timestamp() >= exp:
        return None
    return user_id, topic
