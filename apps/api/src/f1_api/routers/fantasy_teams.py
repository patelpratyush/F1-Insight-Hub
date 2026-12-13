from typing import Annotated

from fastapi import APIRouter, Depends, Query

from f1_api.auth.jwt import Principal, current_principal
from f1_api.deps import DbSession
from f1_api.middleware.rate_limit import rate_limit, user_rate_limit
from f1_api.schemas.fantasy_teams import FantasyTeamState, PricesOut, TeamIn
from f1_api.services.fantasy_teams import FantasyTeamService

router = APIRouter(prefix="/v1/fantasy", tags=["fantasy"])

SeasonParam = Annotated[int, Query(ge=1950, le=2100)]
Reader = Annotated[Principal, Depends(current_principal)]
Writer = Annotated[Principal, Depends(user_rate_limit(30, 60))]


@router.get(
    "/me/team",
    response_model=FantasyTeamState,
    dependencies=[Depends(rate_limit(120, 60))],
    operation_id="getMyFantasyTeam",
)
async def my_team(db: DbSession, principal: Reader, season: SeasonParam) -> FantasyTeamState:
    return await FantasyTeamService(db).state(principal.user_id, season)


@router.put("/me/team", response_model=FantasyTeamState, operation_id="saveMyFantasyTeam")
async def save_team(db: DbSession, principal: Writer, body: TeamIn) -> FantasyTeamState:
    return await FantasyTeamService(db).save(principal.user_id, body)


@router.get(
    "/prices",
    response_model=PricesOut,
    dependencies=[Depends(rate_limit(120, 60))],
    operation_id="getFantasyPrices",
)
async def prices(
    db: DbSession,
    season: SeasonParam,
    round: Annotated[int | None, Query(ge=1, le=30)] = None,
) -> PricesOut:
    return await FantasyTeamService(db).prices(season, round)
