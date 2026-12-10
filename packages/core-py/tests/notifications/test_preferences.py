from datetime import UTC, datetime, time

import pytest
from f1_core.notifications.events import Audience, NotificationEvent, event_id
from f1_core.notifications.preferences import (
    UNSUBSCRIBE_TTL,
    Prefs,
    should_send,
    sign_unsubscribe,
    verify_unsubscribe,
)

SECRET = "test-secret-not-real"  # noqa: S105
EVENT = NotificationEvent(
    id=event_id("race_results", 2025, 3), type="race_results", audience=Audience(), data={}
)
LOCK = NotificationEvent(
    id=event_id("fantasy_lock_reminder", 2025, 3),
    type="fantasy_lock_reminder",
    audience=Audience(),
    data={},
)


def prefs(**over: object) -> Prefs:
    base: dict[str, object] = {
        "email_enabled": True,
        "push_enabled": True,
        "topics": {"race_results": True, "fantasy_lock_reminder": True},
        "timezone": "UTC",
        "quiet_start": time(22, 0),
        "quiet_end": time(7, 0),
    }
    return Prefs(**{**base, **over})  # type: ignore[arg-type]


def test_quiet_hours_wraparound_blocks_at_23_local_and_allows_at_08_local() -> None:
    late = should_send(prefs(), EVENT, "email", datetime(2025, 6, 1, 23, 0, tzinfo=UTC))
    assert not late.send and late.reason == "quiet_hours"
    assert late.defer_until == datetime(2025, 6, 2, 7, 0, tzinfo=UTC)
    early = should_send(prefs(), EVENT, "email", datetime(2025, 6, 2, 3, 0, tzinfo=UTC))
    assert early.defer_until == datetime(2025, 6, 2, 7, 0, tzinfo=UTC)
    assert should_send(prefs(), EVENT, "email", datetime(2025, 6, 2, 8, 0, tzinfo=UTC)).send


def test_quiet_hours_use_user_timezone_not_utc() -> None:
    p = prefs(timezone="America/New_York")  # UTC-4 in June
    at_23_utc = datetime(2025, 6, 1, 23, 0, tzinfo=UTC)  # 19:00 local
    assert should_send(p, EVENT, "push", at_23_utc).send
    at_03_utc = datetime(2025, 6, 2, 3, 0, tzinfo=UTC)  # 23:00 local
    d = should_send(p, EVENT, "push", at_03_utc)
    assert not d.send and d.defer_until == datetime(2025, 6, 2, 11, 0, tzinfo=UTC)


def test_same_day_window_and_unknown_timezone_falls_back_to_utc() -> None:
    p = prefs(timezone="Not/AZone", quiet_start=time(12, 0), quiet_end=time(14, 0))
    assert not should_send(p, EVENT, "push", datetime(2025, 6, 1, 13, 0, tzinfo=UTC)).send
    assert should_send(p, EVENT, "push", datetime(2025, 6, 1, 14, 0, tzinfo=UTC)).send
    equal = prefs(quiet_start=time(9, 0), quiet_end=time(9, 0))
    assert should_send(equal, EVENT, "push", datetime(2025, 6, 1, 9, 0, tzinfo=UTC)).send


def test_urgent_override_only_for_lock_reminder() -> None:
    night = datetime(2025, 6, 1, 23, 0, tzinfo=UTC)
    p = prefs(urgent_override=True)
    assert should_send(p, LOCK, "push", night).send
    assert not should_send(p, EVENT, "push", night).send
    assert not should_send(prefs(), LOCK, "push", night).send


def test_disabled_channel_or_topic_is_not_sent() -> None:
    noon = datetime(2025, 6, 1, 12, 0, tzinfo=UTC)
    assert should_send(prefs(email_enabled=False), EVENT, "email", noon).reason == "channel_off"
    assert should_send(prefs(email_enabled=False), EVENT, "push", noon).send
    off = prefs(topics={"race_results": False})
    assert should_send(off, EVENT, "push", noon).reason == "topic_off"
    assert should_send(prefs(topics={}), EVENT, "push", noon).reason == "topic_off"
    assert should_send(Prefs(), EVENT, "push", noon).reason == "channel_off"  # defaults off


def test_unsubscribe_token_roundtrip_and_tamper_rejected_and_expired_rejected() -> None:
    now = datetime(2025, 6, 1, tzinfo=UTC)
    token = sign_unsubscribe("user|1", "race_results", SECRET, now=now)
    assert verify_unsubscribe(token, SECRET, now=now) == ("user|1", "race_results")
    assert verify_unsubscribe(token, "other-secret", now=now) is None
    body, sig = token.split(".")
    assert verify_unsubscribe(body[:-2] + "AA." + sig, SECRET, now=now) is None
    assert verify_unsubscribe("garbage", SECRET, now=now) is None
    assert verify_unsubscribe("a.b.c", SECRET, now=now) is None
    assert verify_unsubscribe(token, SECRET, now=now + UNSUBSCRIBE_TTL) is None
    with pytest.raises(ValueError, match="secret"):
        sign_unsubscribe("u", "race_results", "", now=now)
    assert verify_unsubscribe(token, "", now=now) is None
