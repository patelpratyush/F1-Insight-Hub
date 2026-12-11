"""Web push with VAPID. Endpoints are user-supplied, so only known push services are
contacted (SSRF guard; the API applies the same list on subscribe)."""

import json
from typing import Any
from urllib.parse import urlsplit

import aiohttp
from f1_db.models import PushSubscription
from pywebpush import WebPushException, webpush_async

from f1_worker.delivery import SendError

PUSH_HOST_SUFFIXES = (
    "fcm.googleapis.com",
    "updates.push.services.mozilla.com",
    "push.services.mozilla.com",
    "notify.windows.com",
    "push.apple.com",
)


def push_host_allowed(endpoint: str, extra_hosts: tuple[str, ...] = ()) -> bool:
    parts = urlsplit(endpoint)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not host:
        return False
    return host in extra_hosts or any(
        host == s or host.endswith("." + s) for s in PUSH_HOST_SUFFIXES
    )


class WebPushSender:
    def __init__(self, private_key: str, subject: str, extra_hosts: tuple[str, ...] = ()) -> None:
        self.private_key, self.subject, self.extra_hosts = private_key, subject, extra_hosts

    async def send(self, sub: PushSubscription, payload: dict[str, Any]) -> None:
        if not push_host_allowed(sub.endpoint, self.extra_hosts):
            raise SendError("push host not allowed", gone=True)
        try:
            await webpush_async(
                subscription_info={
                    "endpoint": sub.endpoint,
                    "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
                },
                data=json.dumps(payload),
                vapid_private_key=self.private_key,
                vapid_claims={"sub": self.subject},
                timeout=10,
                ttl=3600,
            )
        except WebPushException as exc:
            resp = exc.response
            status = getattr(resp, "status", None) or getattr(resp, "status_code", None)
            if status in (404, 410):
                raise SendError(f"http {status}", gone=True) from exc
            if status is None or status == 429 or status >= 500:
                raise SendError(f"push error {status}") from exc
            raise SendError(f"http {status}", permanent=True) from exc
        except (aiohttp.ClientError, OSError, TimeoutError) as exc:  # network: retry later
            raise SendError(type(exc).__name__) from exc
