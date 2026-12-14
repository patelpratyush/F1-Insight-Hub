"""Message text per event type. HTML is built from escaped parts only; urls are same-origin
paths (the service worker refuses anything else)."""

from collections.abc import Mapping
from dataclasses import dataclass
from html import escape
from typing import Any
from urllib.parse import quote

from f1_core.notifications.events import NotificationEvent


@dataclass(frozen=True)
class RenderedMessage:
    subject: str
    body_text: str
    body_html: str
    url: str


def _s(data: Mapping[str, Any], key: str, default: str = "") -> str:
    return str(data.get(key, default))


def _q(data: Mapping[str, Any], key: str) -> str:
    return quote(_s(data, key), safe="")


def _content(event: NotificationEvent) -> tuple[str, str, str]:
    d = event.data
    race = _s(d, "race_name", "the race")
    race_url = f"/races/{_q(d, 'season')}/{_q(d, 'round')}"
    match event.type:
        case "session_starting":
            session, minutes = _s(d, "session_name", "Session"), _s(d, "minutes", "15")
            return (
                f"{session} starts in {minutes} min",
                f"{race}: {session} starts in {minutes} minutes.",
                race_url,
            )
        case "race_results":
            return f"Results: {race}", f"Results for {race} are in.", race_url
        case "favorite_driver_news":
            return (
                f"News: {_s(d, 'driver_name', 'your driver')}",
                _s(d, "title"),
                f"/news?driver={_q(d, 'driver_ref')}",
            )
        case "fantasy_lock_reminder":
            minutes = _s(d, "minutes", "60")
            return (
                f"Fantasy teams lock in {minutes} min",
                f"Your fantasy team for {race} locks in {minutes} minutes.",
                "/fantasy",
            )
        case "fantasy_scored":
            return (
                f"Fantasy scores: {race}",
                f"Your team scored {_s(d, 'points', '0')} points at {race}.",
                "/fantasy",
            )
        case "prediction_published":
            return f"Prediction: {race}", f"The prediction for {race} is out.", "/predictions"


def render(event: NotificationEvent, channel: str, locale: str = "en") -> RenderedMessage:
    """locale is accepted for the interface; only English exists today."""
    subject, body, url = _content(event)
    return RenderedMessage(
        subject=subject,
        body_text=body,
        body_html=f"<p>{escape(body)}</p>",
        url=url,
    )
