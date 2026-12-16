from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request, Response

from f1_api.deps import DbSession, check_season
from f1_api.errors import ProblemError
from f1_api.http_cache import shared_json
from f1_api.middleware.rate_limit import rate_limit
from f1_api.schemas.strategy_history import RaceStrategy
from f1_api.services.strategy_history import StrategyService

router = APIRouter(prefix="/v1/races", tags=["races"])


@router.get(
    "/{season}/{round}/strategy",
    responses={200: {"model": RaceStrategy}},
    dependencies=[Depends(rate_limit(120, 60))],
    operation_id="getRaceStrategy",
)
async def strategy(
    request: Request,
    db: DbSession,
    season: Annotated[int, Path(ge=1950, le=2100)],
    round: Annotated[int, Path(ge=1)],
) -> Response:
    check_season(season)

    async def load() -> object:
        data = await StrategyService(db).race(season, round)
        if data is None:
            raise ProblemError(404, "Not found", f"No race {season} round {round}")
        return data

    return await shared_json(request, load)
