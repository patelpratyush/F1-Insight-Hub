import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request, Response

from f1_api.deps import DbSession, check_season
from f1_api.errors import ProblemError
from f1_api.http_cache import immutable_json, render, shared_json
from f1_api.middleware.rate_limit import rate_limit
from f1_api.schemas.predictions import BacktestsOut, PredictionRunOut, PredictionRunSummary
from f1_api.services.predictions import PredictionsService

router = APIRouter(prefix="/v1/predictions", tags=["predictions"])

Season = Annotated[int, Path(ge=1950, le=2100)]
Round = Annotated[int, Path(ge=1, le=40)]
LIMIT = [Depends(rate_limit(120, 60))]


@router.get(
    "/backtests",
    responses={200: {"model": BacktestsOut}},
    dependencies=LIMIT,
    operation_id="getBacktests",
)
async def backtests(request: Request, db: DbSession) -> Response:
    async def load() -> object:
        data = await PredictionsService(db).backtests()
        if data is None:
            raise ProblemError(404, "Not found", "No backtest has been published yet")
        return data

    return await shared_json(request, load)


# Declared before /{season}/{round}: "runs/<id>" would otherwise match it and fail validation.
@router.get(
    "/runs/{run_id}",
    responses={200: {"model": PredictionRunOut}},
    dependencies=LIMIT,
    operation_id="getPredictionRun",
)
async def run_by_id(request: Request, db: DbSession, run_id: uuid.UUID) -> Response:
    run = await PredictionsService(db).by_id(run_id)
    if run is None:
        raise ProblemError(404, "Not found", f"No prediction run {run_id}")
    return immutable_json(request, render(run))  # runs are immutable


@router.get(
    "/{season}/{round}",
    responses={200: {"model": PredictionRunOut}},
    dependencies=LIMIT,
    operation_id="getLatestPrediction",
)
async def latest(request: Request, db: DbSession, season: Season, round: Round) -> Response:
    check_season(season)

    async def load() -> object:
        run = await PredictionsService(db).latest(season, round)
        if run is None:
            raise ProblemError(404, "Not found", f"No prediction for {season} round {round} yet")
        return run

    return await shared_json(request, load)


@router.get(
    "/{season}/{round}/history",
    responses={200: {"model": list[PredictionRunSummary]}},
    dependencies=LIMIT,
    operation_id="getPredictionHistory",
)
async def history(request: Request, db: DbSession, season: Season, round: Round) -> Response:
    check_season(season)
    return await shared_json(request, lambda: PredictionsService(db).history(season, round))
