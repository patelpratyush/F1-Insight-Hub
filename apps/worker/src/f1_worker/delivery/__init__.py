"""Notification channels. Senders raise SendError; the delivery job decides retry/drop."""

from typing import Any, Protocol

from f1_core.notifications.render import RenderedMessage
from f1_db.models import PushSubscription


class SendError(Exception):
    """permanent: do not retry. gone: the push subscription no longer exists."""

    def __init__(self, message: str, *, permanent: bool = False, gone: bool = False) -> None:
        super().__init__(message)
        self.permanent = permanent or gone
        self.gone = gone


class EmailSender(Protocol):
    async def send(self, to: str, user_id: str, topic: str, msg: RenderedMessage) -> None: ...


class PushSender(Protocol):
    async def send(self, sub: PushSubscription, payload: dict[str, Any]) -> None: ...
