"""Notification event types. Ids are deterministic, so a re-triggered event dedupes."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

EventType = Literal[
    "session_starting",
    "race_results",
    "favorite_driver_news",
    "fantasy_lock_reminder",
    "fantasy_scored",
    "prediction_published",
]
EVENT_TYPES: tuple[EventType, ...] = (
    "session_starting",
    "race_results",
    "favorite_driver_news",
    "fantasy_lock_reminder",
    "fantasy_scored",
    "prediction_published",
)
Channel = Literal["email", "push"]
CHANNELS: tuple[Channel, ...] = ("email", "push")


@dataclass(frozen=True)
class Audience:
    """Who may receive an event (each user still needs the topic enabled).
    Empty = every user; favorites = users who favourited any (kind, ref);
    user_ids = exactly these users."""

    favorites: tuple[tuple[str, str], ...] = ()
    user_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class NotificationEvent:
    id: str
    type: EventType
    audience: Audience
    data: Mapping[str, Any] = field(default_factory=dict)


def event_id(type_: str, *parts: object) -> str:
    if type_ not in EVENT_TYPES:
        raise ValueError(f"unknown event type {type_!r}")
    return ":".join([type_, *(str(p) for p in parts)])
