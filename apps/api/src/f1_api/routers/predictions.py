import uuid
from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from pydantic import BaseModel

from f1_api.deps import DbSession, check_season
from f1_api.errors import ProblemError
from f1_api.http_cache import immutable_json, render, shared_json
from f1_api.middleware.rate_limit import rate_limit
from f1_api.schemas.predictions import (
    BacktestsOut,
    ExplanationOut,
    PredictionRunOut,
    PredictionRunSummary,
    PredictionSimulationOut,
)
from f1_api.services.predictions import PredictionsService

router = APIRouter(prefix="/v1/predictions", tags=["predictions"])

Season = Annotated[int, Path(ge=1950, le=2100)]
Round = Annotated[int, Path(ge=1, le=40)]
LIMIT = [Depends(rate_limit(120, 60))]
COMPUTE = [Depends(rate_limit(30, 60))]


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


async def _computed(
    request: Request, key: str, load: Callable[[], Awaitable[BaseModel]]
) -> Response:
    """Runs never change and the maths is seeded, so each answer is worked out once."""

    async def build() -> bytes:
        return render(await load())

    return immutable_json(request, await request.app.state.simulation_cache.get(key, build))


@router.get(
    "/runs/{run_id}/simulation",
    responses={200: {"model": PredictionSimulationOut}},
    dependencies=COMPUTE,
    operation_id="getPredictionSimulation",
)
async def simulation(request: Request, db: DbSession, run_id: uuid.UUID) -> Response:
    return await _computed(
        request, f"{run_id}/simulation", lambda: PredictionsService(db).simulation(run_id)
    )


@router.get(
    "/runs/{run_id}/scenario",
    responses={200: {"model": PredictionSimulationOut}},
    dependencies=COMPUTE,
    operation_id="simulatePredictionScenario",
)
async def scenario(
    request: Request,
    db: DbSession,
    run_id: uuid.UUID,
    n: Annotated[int, Query(ge=100, le=10_000)] = 1_000,
    seed: Annotated[int, Query(ge=0, lt=2**31)] = 0,
    rain: Annotated[float | None, Query(ge=0, le=1)] = None,
    safety_car: Annotated[float | None, Query(ge=0, le=1)] = None,
) -> Response:
    return await _computed(
        request,
        f"{run_id}/scenario/{n}/{seed}/{rain}/{safety_car}",
        lambda: PredictionsService(db).scenario(
            run_id, n=n, seed=seed, rain=rain, safety_car=safety_car
        ),
    )


@router.get(
    "/runs/{run_id}/explanation",
    responses={200: {"model": ExplanationOut}},
    dependencies=COMPUTE,
    operation_id="explainPrediction",
)
async def explanation(request: Request, db: DbSession, run_id: uuid.UUID) -> Response:
    return await _computed(
        request, f"{run_id}/explanation", lambda: PredictionsService(db).explanation(run_id)
    )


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
