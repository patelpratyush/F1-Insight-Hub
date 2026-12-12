"""Push endpoint canonicalisation shared by the api (on subscribe) and the worker (on send),
so both parse the user-supplied URL the same way (SSRF guard against parser differentials)."""

import ipaddress
from urllib.parse import urlsplit

PUSH_HOST_SUFFIXES = (
    "fcm.googleapis.com",
    "updates.push.services.mozilla.com",
    "push.services.mozilla.com",
    "notify.windows.com",
    "push.apple.com",
)
MAX_ENDPOINT = 2048


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def canonical_push_endpoint(url: str, extra_hosts: tuple[str, ...] = ()) -> str | None:
    """`https://<host><path>[?query]` for a known push service, or None. Rejects anything a
    different URL parser could read another way: backslashes, userinfo, control characters,
    whitespace, percent-encoding in the authority, non-443 ports and IP-literal hosts."""
    if len(url) > MAX_ENDPOINT or "\\" in url:
        return None
    if any(c.isspace() or ord(c) < 0x20 or ord(c) == 0x7F for c in url):
        return None
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    if parts.scheme != "https" or "@" in parts.netloc or "%" in parts.netloc:
        return None
    if port not in (None, 443):
        return None
    host = (parts.hostname or "").lower()
    if not host or _is_ip(host) or host.startswith("[") or ":" in host:
        return None
    allowed = host in extra_hosts or any(
        host == s or host.endswith("." + s) for s in PUSH_HOST_SUFFIXES
    )
    if not allowed:
        return None
    path = parts.path or "/"
    return f"https://{host}{path}" + (f"?{parts.query}" if parts.query else "")
