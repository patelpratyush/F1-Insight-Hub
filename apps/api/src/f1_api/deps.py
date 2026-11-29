from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated

from f1_db.storage import ObjectStore
from fastapi import Depends, Query, Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from f1_api.errors import ProblemError


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.session_factory() as session:
        yield session


def get_redis(request: Request) -> Redis:
    redis: Redis = request.app.state.redis
    return redis


def get_store(request: Request) -> ObjectStore | None:
    store: ObjectStore | None = getattr(request.app.state, "store", None)
    return store


DbSession = Annotated[AsyncSession, Depends(get_db)]
RedisDep = Annotated[Redis, Depends(get_redis)]
StoreDep = Annotated[ObjectStore | None, Depends(get_store)]

SeasonQuery = Annotated[int | None, Query(ge=1950, le=2100)]


def check_season(season: int) -> None:
    if season > datetime.now(UTC).year + 1:
        raise ProblemError(422, "Validation error", "season is in the far future")


def current_year() -> int:
    return datetime.now(UTC).year
