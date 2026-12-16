from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response

from f1_api.deps import DbSession
from f1_api.errors import ProblemError
from f1_api.http_cache import shared_json
from f1_api.middleware.rate_limit import rate_limit
from f1_api.schemas.news import NewsPage
from f1_api.services.news import NewsService, decode_cursor

router = APIRouter(prefix="/v1/news", tags=["news"])


@router.get(
    "",
    responses={200: {"model": NewsPage}},
    dependencies=[Depends(rate_limit(120, 60))],
    operation_id="listNews",
)
async def news(
    request: Request,
    db: DbSession,
    driver: Annotated[str | None, Query(max_length=64)] = None,
    team: Annotated[str | None, Query(max_length=64)] = None,
    before: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> Response:
    cursor = None
    if before:
        try:
            cursor = decode_cursor(before)
        except ValueError as exc:
            raise ProblemError(422, "Validation error", "Invalid cursor") from exc
    return await shared_json(request, lambda: NewsService(db).page(limit, cursor, driver, team))
