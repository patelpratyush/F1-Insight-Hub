from f1_db.models import IngestionRun
from fastapi import APIRouter
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on

from f1_api.deps import DbSession
from f1_api.schemas.meta import FreshnessOut

router = APIRouter(prefix="/v1/meta", tags=["meta"])


@router.get("/freshness", response_model=list[FreshnessOut], operation_id="getFreshness")
async def freshness(db: DbSession) -> list[FreshnessOut]:
    # One round trip: the database can be a region away.
    succeeded = (
        select(IngestionRun.job, func.max(IngestionRun.finished_at).label("at"))
        .where(IngestionRun.status == "success")
        .group_by(IngestionRun.job)
        .subquery()
    )
    rows = await db.execute(
        select(IngestionRun.job, IngestionRun.status, succeeded.c.at)
        .outerjoin(succeeded, succeeded.c.job == IngestionRun.job)
        .ext(distinct_on(IngestionRun.job))
        .order_by(IngestionRun.job, IngestionRun.started_at.desc())
    )
    return [
        FreshnessOut(job=job, last_success_at=at, last_status=status) for job, status, at in rows
    ]
