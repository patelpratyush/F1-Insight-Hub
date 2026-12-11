"""Email via Resend's HTTP API (plain httpx; no SDK needed for one endpoint)."""

from html import escape
from urllib.parse import quote

import httpx
from f1_core.notifications.preferences import sign_unsubscribe
from f1_core.notifications.render import RenderedMessage

from f1_worker.delivery import SendError


class ResendEmailSender:
    URL = "https://api.resend.com/emails"

    def __init__(
        self,
        api_key: str,
        sender: str,
        unsubscribe_secret: str,
        web_base_url: str,
        api_base_url: str,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.api_key, self.sender, self.secret = api_key, sender, unsubscribe_secret
        self.web, self.api = web_base_url.rstrip("/"), api_base_url.rstrip("/")
        self.client = client or httpx.AsyncClient(timeout=10.0)

    async def send(self, to: str, user_id: str, topic: str, msg: RenderedMessage) -> None:
        token = quote(sign_unsubscribe(user_id, topic, self.secret), safe="")
        one_click = f"{self.api}/v1/notifications/unsubscribe?token={token}"  # RFC 8058 POST
        page = f"{self.web}/unsubscribe?token={token}"  # human link: a page that POSTs
        link = self.web + msg.url
        html = (
            f"{msg.body_html}"
            f'<p><a href="{escape(link)}">Open F1 Insight Hub</a></p>'
            f'<p style="font-size:12px"><a href="{escape(page)}">Unsubscribe</a></p>'
        )
        text = f"{msg.body_text}\n\n{link}\n\nUnsubscribe: {page}\n"
        try:
            resp = await self.client.post(
                self.URL,
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "from": self.sender,
                    "to": [to],
                    "subject": msg.subject,
                    "html": html,
                    "text": text,
                    "headers": {
                        "List-Unsubscribe": f"<{one_click}>",
                        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
                    },
                },
            )
        except httpx.HTTPError as exc:
            raise SendError(f"{type(exc).__name__}") from exc
        if resp.status_code == 429 or resp.status_code >= 500:
            raise SendError(f"http {resp.status_code}")
        if resp.status_code >= 400:  # bad address, rejected content: retrying won't help
            raise SendError(f"http {resp.status_code}", permanent=True)
