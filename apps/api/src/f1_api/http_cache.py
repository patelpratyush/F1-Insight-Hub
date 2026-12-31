import hashlib
import json
import logging
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from time import monotonic

from fastapi import Request, Response
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel

log = logging.getLogger(__name__)

# s-maxage lets a CDN answer without waking the API or the database; a deployment empties it.
CACHE = "public, max-age=60, s-maxage=300, stale-while-revalidate=600"
# A CDN must not hand a copy made for a server (no Origin, so no CORS header) to a browser.
VARY = {"Vary": "Origin"}


def _dumps(payload: object) -> str:
    return json.dumps(jsonable_encoder(payload), separators=(",", ":"), sort_keys=True)


def _respond(request: Request, body: str) -> Response:
    etag = 'W/"' + hashlib.sha256(body.encode()).hexdigest()[:24] + '"'
    headers = {"ETag": etag, "Cache-Control": CACHE, **VARY}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(body, media_type="application/json", headers=headers)


def cached_json(request: Request, payload: object) -> Response:
    return _respond(request, _dumps(payload))


def response_key(request: Request) -> str:
    """Route template + path params + the route's own query params, sorted: unknown params
    cannot mint new keys, and ?a=1&b=2 shares an entry with ?b=2&a=1."""
    route = request.scope.get("route")
    known = {p.alias for p in route.dependant.query_params} if route else set()
    query = sorted((k, v) for k, v in request.query_params.multi_items() if k in known)
    path = sorted(request.path_params.items())
    return f"rc:{getattr(route, 'path', request.url.path)}:{json.dumps([path, query])}"


LOCAL_TTL = 2.0  # seconds; caps how stale one process can be behind Redis
LOCAL_MAX = 256
# shortcut: per-process copy in front of Redis, since one process cannot do a Redis GET per
# hot read at the load budget; drop it if Redis round-trips get cheap enough.
_local: OrderedDict[str, tuple[float, str]] = OrderedDict()


async def shared_json(request: Request, load: Callable[[], Awaitable[object]]) -> Response:
    """cached_json, with the rendered body kept in Redis for a few seconds so hot public
    reads skip the database. Redis trouble falls through to a normal load."""
    ttl: int = request.app.state.settings.response_cache_ttl
    if ttl <= 0:
        return cached_json(request, await load())
    key = response_key(request)
    now = monotonic()
    hit = _local.get(key)
    if hit is not None and hit[0] > now:
        return _respond(request, hit[1])
    redis = request.app.state.redis
    try:
        body: str | None = await redis.get(key)
    except Exception:
        log.warning("response cache unavailable, failing open")
        body = None
    if body is None:
        body = _dumps(await load())
        try:
            await redis.set(key, body, ex=ttl)
        except Exception:
            log.warning("response cache unavailable, failing open")
    _local[key] = (now + min(LOCAL_TTL, ttl), body)
    _local.move_to_end(key)
    if len(_local) > LOCAL_MAX:
        _local.popitem(last=False)
    return _respond(request, body)


IMMUTABLE = "public, max-age=31536000, immutable"
# Worked out from data that never changes, by code that does: browsers check again within the hour.
DERIVED = "public, max-age=3600, s-maxage=31536000, stale-while-revalidate=604800"


def render(model: BaseModel) -> bytes:
    """Compact JSON via pydantic-core: ~10x faster than jsonable_encoder for big float arrays."""
    return model.__pydantic_serializer__.to_json(model)


def immutable_json(request: Request, body: bytes, cache: str = IMMUTABLE) -> Response:
    """For finished sessions: telemetry never changes, so a strong ETag and a year of caching."""
    etag = '"' + hashlib.sha256(body).hexdigest()[:32] + '"'
    headers = {"ETag": etag, "Cache-Control": cache, **VARY}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(body, media_type="application/json", headers=headers)
