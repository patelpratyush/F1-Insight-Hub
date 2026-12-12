from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request

from f1_api.auth.jwt import Principal, admin_principal
from f1_api.deps import DbSession
from f1_api.middleware.rate_limit import user_rate_limit
from f1_api.schemas.fantasy_admin import RescoreIn, RescoreOut, RulesIn, RulesVersionOut
from f1_api.services.fantasy_admin import FantasyAdminService

router = APIRouter(
    prefix="/v1/admin/fantasy",
    tags=["fantasy-admin"],
    dependencies=[Depends(user_rate_limit(30, 60))],
)

Admin = Annotated[Principal, Depends(admin_principal)]


@router.post(
    "/rules", response_model=RulesVersionOut, status_code=201, operation_id="createScoringRules"
)
async def create_rules(db: DbSession, admin: Admin, body: RulesIn) -> RulesVersionOut:
    return await FantasyAdminService(db, admin.user_id).create_rules(body)


@router.post(
    "/rules/{version}/activate", response_model=RulesVersionOut, operation_id="activateScoringRules"
)
async def activate(
    db: DbSession, admin: Admin, version: Annotated[int, Path(ge=1)]
) -> RulesVersionOut:
    return await FantasyAdminService(db, admin.user_id).activate(version)


@router.post(
    "/rescore", response_model=RescoreOut, status_code=202, operation_id="rescoreFantasyRace"
)
async def rescore(request: Request, db: DbSession, admin: Admin, body: RescoreIn) -> RescoreOut:
    await FantasyAdminService(db, admin.user_id).rescore(body, request.app.state.settings.redis_url)
    return RescoreOut(queued=True)
