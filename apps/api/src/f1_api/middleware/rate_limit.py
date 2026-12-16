import hmac
import ipaddress
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request

from f1_api.auth.jwt import Principal, current_principal
from f1_api.errors import ProblemError

log = logging.getLogger(__name__)


def client_ip(request: Request) -> str:
    """Client address for rate limiting.

    Behind N trusted proxies, the Nth address from the right of X-Forwarded-For was appended
    by our own proxy; everything left of it is client-controlled and must be ignored.
    Our web server calls the api for many viewers from one address; it names the viewer in
    X-F1-Client-IP, trusted only alongside the shared secret.
    """
    secret: str = getattr(request.app.state, "internal_proxy_secret", "")
    proof = request.headers.get("x-f1-proxy-secret", "")
    if secret and hmac.compare_digest(proof.encode(), secret.encode()):
        try:
            return str(ipaddress.ip_address(request.headers.get("x-f1-client-ip", "").strip()))
        except ValueError:
            pass
    hops: int = getattr(request.app.state, "trusted_proxy_hops", 0)
    forwarded = [
        h.strip() for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()
    ]
    if hops > 0 and len(forwarded) >= hops:
        return forwarded[-hops]
    return request.client.host if request.client else "unknown"


async def _hit(request: Request, key_base: str, limit: int, window_seconds: int) -> None:
    bucket = int(time.time()) // window_seconds
    key = f"{key_base}:{bucket}"
    try:
        redis = request.app.state.redis
        count = await redis.incr(key)
        if count == 1:
            await redis.expire(key, window_seconds)
    except Exception:
        log.warning("rate limiter unavailable, failing open")
        return
    if count > limit:
        retry_after = window_seconds - (int(time.time()) % window_seconds)
        err = ProblemError(429, "Too many requests", f"Retry in {retry_after}s")
        err.headers = {"Retry-After": str(retry_after)}
        raise err


def rate_limit(limit: int, window_seconds: int) -> Callable[[Request], Awaitable[None]]:
    async def dependency(request: Request) -> None:
        # Route template (/v1/drivers/{ref}), not the concrete URL: one bucket per route.
        path = getattr(request.scope.get("route"), "path", request.url.path)
        await _hit(request, f"rl:{path}:{client_ip(request)}", limit, window_seconds)

    return dependency


def user_rate_limit(
    limit: int,
    window_seconds: int,
    authenticate: Callable[[Request], Principal] = current_principal,
) -> Callable[[Request, Principal], Awaitable[Principal]]:
    """Authenticates (with `authenticate`) and limits per user per route; use it as the
    route's principal."""

    async def dependency(
        request: Request, principal: Annotated[Principal, Depends(authenticate)]
    ) -> Principal:
        route = request.scope.get("route")
        path = getattr(route, "path", request.url.path)  # template, so ids cannot dodge it
        await _hit(request, f"rlu:{path}:{principal.user_id}", limit, window_seconds)
        return principal

    return dependency
