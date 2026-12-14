"""Web push with VAPID. Endpoints are user-supplied, so only known push services are
contacted (SSRF guard shared with the api: f1_core.notifications.push)."""

import json
from typing import Any

import aiohttp
from f1_core.notifications.push import canonical_push_endpoint
from f1_db.models import PushSubscription
from pywebpush import WebPushException, webpush_async

from f1_worker.delivery import SendError


class WebPushSender:
    def __init__(self, private_key: str, subject: str, extra_hosts: tuple[str, ...] = ()) -> None:
        self.private_key, self.subject, self.extra_hosts = private_key, subject, extra_hosts

    async def send(self, sub: PushSubscription, payload: dict[str, Any]) -> None:
        # Re-check with the api's canonicaliser: never POST to a URL that would not be stored
        # today (rows from before a rule change, or a parser differential).
        endpoint = canonical_push_endpoint(sub.endpoint, self.extra_hosts)
        if endpoint is None:
            raise SendError("push endpoint not allowed", permanent=True)
        try:
            await webpush_async(
                subscription_info={
                    "endpoint": endpoint,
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
