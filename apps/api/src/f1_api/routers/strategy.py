import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request

from f1_api.deps import DbSession, RedisDep
from f1_api.errors import ProblemError
from f1_api.middleware.rate_limit import rate_limit
from f1_api.schemas.strategy import (
    SimulateIn,
    SimulationOut,
    TimelineIn,
    TimelinesOut,
    TrackDefaultsOut,
)
from f1_api.services.strategy import StrategySimulationService

router = APIRouter(prefix="/v1/strategy", tags=["strategy"])


@router.post(
    "/simulate",
    response_model=SimulationOut,
    dependencies=[Depends(rate_limit(20, 60))],  # CPU heavy
    operation_id="simulateStrategies",
)
async def simulate(
    request: Request, db: DbSession, redis: RedisDep, body: SimulateIn
) -> SimulationOut:
    return await StrategySimulationService(db, redis, request.app.state.explainer).simulate(body)


@router.post(
    "/timeline",
    response_model=TimelinesOut,
    dependencies=[Depends(rate_limit(120, 60))],  # a few hundred additions, stores nothing
    operation_id="getStrategyTimeline",
)
async def timeline(
    request: Request, db: DbSession, redis: RedisDep, body: TimelineIn
) -> TimelinesOut:
    return await StrategySimulationService(db, redis, request.app.state.explainer).timeline(body)


@router.get(
    "/tracks/{season}/{round}",
    response_model=TrackDefaultsOut,
    dependencies=[Depends(rate_limit(120, 60))],
    operation_id="getStrategyTrackDefaults",
)
async def track(
    request: Request,
    db: DbSession,
    redis: RedisDep,
    season: Annotated[int, Path(ge=1950, le=2100)],
    round: Annotated[int, Path(ge=1, le=40)],
) -> TrackDefaultsOut:
    service = StrategySimulationService(db, redis, request.app.state.explainer)
    out = await service.track(season, round)
    if out is None:
        raise ProblemError(404, "Not found", f"No race {season} round {round}")
    return out


@router.get(
    "/simulations/{sim_id}",
    response_model=SimulationOut,
    dependencies=[Depends(rate_limit(120, 60))],
    operation_id="getStrategySimulation",
)
async def simulation(
    request: Request, db: DbSession, redis: RedisDep, sim_id: uuid.UUID
) -> SimulationOut:
    out = await StrategySimulationService(db, redis, request.app.state.explainer).get(sim_id)
    if out is None:
        raise ProblemError(404, "Not found", f"No strategy simulation {sim_id}")
    return out
