import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response

from f1_api.auth.jwt import Principal
from f1_api.deps import DbSession
from f1_api.middleware.rate_limit import user_rate_limit
from f1_api.schemas.leagues import JoinIn, LeagueDetail, LeagueIn, LeagueOut
from f1_api.services.leagues import LeagueService

router = APIRouter(prefix="/v1/fantasy/leagues", tags=["fantasy"])

Reader = Annotated[Principal, Depends(user_rate_limit(120, 60))]
Writer = Annotated[Principal, Depends(user_rate_limit(30, 60))]
Joiner = Annotated[Principal, Depends(user_rate_limit(10, 60))]  # slows invite-code guessing


@router.post("", response_model=LeagueOut, status_code=201, operation_id="createLeague")
async def create_league(db: DbSession, principal: Writer, body: LeagueIn) -> LeagueOut:
    return await LeagueService(db).create(principal.user_id, body)


@router.post("/join", response_model=LeagueOut, operation_id="joinLeague")
async def join_league(db: DbSession, principal: Joiner, body: JoinIn) -> LeagueOut:
    return await LeagueService(db).join(principal.user_id, body.invite_code)


@router.get("", response_model=list[LeagueOut], operation_id="listMyLeagues")
async def my_leagues(db: DbSession, principal: Reader) -> list[LeagueOut]:
    return await LeagueService(db).mine(principal.user_id)


@router.get("/{league_id}", response_model=LeagueDetail, operation_id="getLeague")
async def league(db: DbSession, principal: Reader, league_id: uuid.UUID) -> LeagueDetail:
    return await LeagueService(db).detail(principal.user_id, league_id)


@router.delete("/{league_id}/members/{user_id}", status_code=204, operation_id="removeLeagueMember")
async def remove_member(
    db: DbSession, principal: Writer, league_id: uuid.UUID, user_id: str
) -> Response:
    await LeagueService(db).remove(principal.user_id, league_id, user_id)
    return Response(status_code=204)
