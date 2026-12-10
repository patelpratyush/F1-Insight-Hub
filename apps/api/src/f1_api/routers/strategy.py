import uuid

from fastapi import APIRouter, Depends, Request

from f1_api.deps import DbSession, RedisDep
from f1_api.errors import ProblemError
from f1_api.middleware.rate_limit import rate_limit
from f1_api.schemas.strategy import SimulateIn, SimulationOut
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
