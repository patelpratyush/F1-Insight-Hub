from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from f1_api.auth.jwt import Principal, reauth_principal
from f1_api.deps import DbSession
from f1_api.errors import ProblemError
from f1_api.middleware.rate_limit import user_rate_limit
from f1_api.schemas.account import EXPORT_FILENAME, DeletionOut
from f1_api.services.account import AccountService, export_json

router = APIRouter(prefix="/v1/account", tags=["account"])
REAUTH_PURPOSE = "account-delete"


@router.get(
    "/export",
    operation_id="exportAccount",
    response_class=StreamingResponse,
    responses={200: {"content": {"application/json": {}}, "description": "All personal data"}},
)
async def export_account(
    request: Request, user: Annotated[Principal, Depends(user_rate_limit(5, 60))]
) -> StreamingResponse:
    return StreamingResponse(
        export_json(request.app.state.session_factory, user.user_id),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="{EXPORT_FILENAME}"',
            "Cache-Control": "no-store",
        },
    )


@router.delete("", status_code=202, response_model=DeletionOut, operation_id="deleteAccount")
async def delete_account(
    request: Request,
    db: DbSession,
    user: Annotated[Principal, Depends(user_rate_limit(5, 60, reauth_principal(REAUTH_PURPOSE)))],
) -> DeletionOut:
    await AccountService(db, user.user_id).mark_deleted()
    # The data that must go now is gone; the daily sweep (purge_overdue) purges the rest if there is
    # no queue, or if Redis is down.
    if not request.app.state.settings.redis_url:
        return DeletionOut(status="pending_deletion")
    try:
        from arq import create_pool
        from arq.connections import RedisSettings

        redis = RedisSettings.from_dsn(request.app.state.settings.redis_url)
        redis.conn_retries = 1
        pool = await create_pool(redis)
        try:
            await pool.enqueue_job(
                "account_purge_task", user.user_id, _job_id=f"account_purge:{user.user_id}"
            )
        finally:
            await pool.aclose()
    except Exception as exc:
        raise ProblemError(
            503, "Service unavailable", "Deletion recorded; it will complete within a day"
        ) from exc
    return DeletionOut(status="pending_deletion")
