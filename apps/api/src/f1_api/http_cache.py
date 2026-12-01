import hashlib
import json

from fastapi import Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel

CACHE = "public, max-age=60, stale-while-revalidate=300"


def cached_json(request: Request, payload: object) -> Response:
    body = json.dumps(jsonable_encoder(payload), separators=(",", ":"), sort_keys=True)
    etag = 'W/"' + hashlib.sha256(body.encode()).hexdigest()[:24] + '"'
    headers = {"ETag": etag, "Cache-Control": CACHE}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return JSONResponse(json.loads(body), headers=headers)


IMMUTABLE = "public, max-age=31536000, immutable"


def render(model: BaseModel) -> bytes:
    """Compact JSON via pydantic-core: ~10x faster than jsonable_encoder for big float arrays."""
    return model.__pydantic_serializer__.to_json(model)


def immutable_json(request: Request, body: bytes) -> Response:
    """For finished sessions: telemetry never changes, so a strong ETag and a year of caching."""
    etag = '"' + hashlib.sha256(body).hexdigest()[:32] + '"'
    headers = {"ETag": etag, "Cache-Control": IMMUTABLE}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(body, media_type="application/json", headers=headers)
