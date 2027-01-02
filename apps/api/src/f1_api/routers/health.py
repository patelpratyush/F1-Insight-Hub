from fastapi import APIRouter, Request, Response
from sqlalchemy import text

from f1_api.deps import DbSession, RedisDep

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz(request: Request, response: Response) -> dict[str, str]:
    # What starting this process cost: the only way to see it in production.
    if (cost := getattr(request.app.state, "start_cpu_ms", None)) is not None:
        response.headers["Server-Timing"] = f"start;dur={cost}"
    return {"status": "ok"}


@router.get("/readyz")
async def readyz(
    request: Request, db: DbSession, redis: RedisDep, response: Response
) -> dict[str, str]:
    """ok, down, or off for a part this deployment doesn't use. Only "down" makes it unready."""
    settings = request.app.state.settings
    result = {"postgres": "ok", "redis": "ok" if settings.redis_url else "off"}
    result["telemetry_files"] = "ok" if settings.s3_bucket else "off"  # configured, not probed
    try:
        await db.execute(text("select 1"))
    except Exception:
        result["postgres"] = "down"
    try:
        await redis.ping()
    except Exception:
        result["redis"] = "down"
    if "down" in result.values():
        response.status_code = 503
    return result
