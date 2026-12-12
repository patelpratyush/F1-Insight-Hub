from typing import Annotated

from fastapi import APIRouter, Depends, Query

from f1_api.auth.jwt import Principal
from f1_api.deps import DbSession, RedisDep
from f1_api.middleware.rate_limit import user_rate_limit
from f1_api.schemas.leaderboards import Leaderboard
from f1_api.services.leaderboards import LeaderboardService

router = APIRouter(prefix="/v1/fantasy", tags=["fantasy"])

UUID_RE = "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"


@router.get("/leaderboard", response_model=Leaderboard, operation_id="getFantasyLeaderboard")
async def leaderboard(
    db: DbSession,
    redis: RedisDep,
    principal: Annotated[Principal, Depends(user_rate_limit(120, 60))],
    season: Annotated[int, Query(ge=1950, le=2100)],
    scope: Annotated[str, Query(pattern=f"^(global|league:{UUID_RE})$")] = "global",
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
) -> Leaderboard:
    return await LeaderboardService(db, redis).board(
        principal.user_id, season, scope, page, page_size
    )
