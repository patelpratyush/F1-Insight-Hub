import uuid
from collections.abc import Awaitable, Callable
from typing import Annotated, Any

from f1_db.storage import ObjectStore
from fastapi import APIRouter, Depends, Path, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from f1_api.deps import DbSession, SeasonQuery, StoreDep, check_season, current_year
from f1_api.http_cache import DERIVED, immutable_json, render, shared_json
from f1_api.middleware.rate_limit import rate_limit
from f1_api.schemas.telemetry import (
    CompareOut,
    CornersOut,
    LapsOut,
    PathOut,
    ProcessingOut,
    TelemetrySessionOut,
    TrackLineOut,
    TrackOut,
)
from f1_api.services.telemetry import TELEMETRY_TYPES, TelemetryService, parse_lap_ref

router = APIRouter(prefix="/v1/telemetry", tags=["telemetry"])
RETRY_AFTER = "15"
HOURS_LATER = "10800"

Season = Annotated[int, Path(ge=2018, le=2100)]
Round = Annotated[int, Path(ge=1, le=40)]
SessionType = Annotated[str, Path(pattern="^(" + "|".join(TELEMETRY_TYPES) + ")$")]
PROCESSING: dict[int | str, dict[str, Any]] = {
    202: {"model": ProcessingOut, "description": "Telemetry not processed yet"}
}


def _service(request: Request, db: AsyncSession, store: ObjectStore | None) -> TelemetryService:
    return TelemetryService(db, store, request.app.state.lap_cache, request.app.state.circuit_cache)


async def _render_compare(
    service: TelemetryService, sid: uuid.UUID, a: tuple[str, int], b: tuple[str, int]
) -> bytes:
    return render(await service.compare(sid, a, b))


def _processing(status: str) -> JSONResponse:
    after = HOURS_LATER if status == "waiting" else RETRY_AFTER
    return JSONResponse({"status": status}, status_code=202, headers={"Retry-After": after})


@router.get(
    "/sessions",
    responses={200: {"model": list[TelemetrySessionOut]}},
    dependencies=[Depends(rate_limit(120, 60))],
    operation_id="getTelemetrySessions",
)
async def sessions(
    request: Request, db: DbSession, store: StoreDep, season: SeasonQuery = None
) -> Response:
    year = season if season is not None else current_year()
    check_season(year)
    return await shared_json(request, lambda: _service(request, db, store).sessions(year))


@router.get(
    "/{season}/{rnd}/{session}/laps",
    responses={200: {"model": LapsOut}, **PROCESSING},
    dependencies=[Depends(rate_limit(120, 60))],
    operation_id="getTelemetryLaps",
)
async def laps(
    request: Request,
    db: DbSession,
    store: StoreDep,
    season: Season,
    rnd: Round,
    session: SessionType,
) -> Response:
    service = _service(request, db, store)
    ref = await service.session_ref(season, rnd, session)
    if ref.status != "ready":
        return _processing(ref.status)
    body = render(LapsOut(status="ready", laps=await service.laps(ref.id)))
    return immutable_json(request, body)


@router.get(
    "/{season}/{rnd}/{session}/compare",
    responses={200: {"model": CompareOut}, **PROCESSING},
    dependencies=[Depends(rate_limit(120, 60))],
    operation_id="compareTelemetry",
)
async def compare(
    request: Request,
    db: DbSession,
    store: StoreDep,
    season: Season,
    rnd: Round,
    session: SessionType,
    a: Annotated[str, Query(max_length=50)],
    b: Annotated[str, Query(max_length=50)],
) -> Response:
    lap_a, lap_b = parse_lap_ref(a, "a"), parse_lap_ref(b, "b")
    service = _service(request, db, store)
    # Finished-session telemetry never changes: a cached body skips the database entirely.
    key = f"{season}/{rnd}/{session}/{a}/{b}"
    cache = request.app.state.compare_cache
    body = cache.peek(key)
    if body is None:
        ref = await service.session_ref(season, rnd, session)
        if ref.status != "ready":
            return _processing(ref.status)
        body = await cache.get(key, lambda: _render_compare(service, ref.id, lap_a, lap_b))
    return immutable_json(request, body)


@router.get(
    "/{season}/{rnd}/{session}/track",
    responses={200: {"model": TrackOut}, **PROCESSING},
    dependencies=[Depends(rate_limit(120, 60))],
    operation_id="getTelemetryTrack",
)
async def track(
    request: Request,
    db: DbSession,
    store: StoreDep,
    season: Season,
    rnd: Round,
    session: SessionType,
    driver: Annotated[str, Query(pattern=r"^[a-z0-9_]{2,40}$")],
    lap: Annotated[int, Query(ge=1, le=999)],
) -> Response:
    service = _service(request, db, store)
    ref = await service.session_ref(season, rnd, session)
    if ref.status != "ready":
        return _processing(ref.status)
    return immutable_json(request, render(await service.track(ref.id, driver, lap)))


async def _rendered(
    request: Request,
    service: TelemetryService,
    where: tuple[int, int, str],
    what: str,
    load: Callable[[uuid.UUID], Awaitable[BaseModel]],
) -> Response:
    """Body from the shared cache of rendered finished-session responses, or built and kept."""
    key = "/".join(map(str, (*where, what)))
    cache = request.app.state.compare_cache
    body = cache.peek(key)
    if body is None:
        ref = await service.session_ref(*where)
        if ref.status != "ready":
            return _processing(ref.status)

        async def build() -> bytes:
            return render(await load(ref.id))

        body = await cache.get(key, build)
    return immutable_json(request, body, DERIVED)


@router.get(
    "/{season}/{rnd}/{session}/circuit",
    responses={200: {"model": TrackLineOut}, **PROCESSING},
    dependencies=[Depends(rate_limit(60, 60))],
    operation_id="getTelemetryCircuit",
)
async def circuit(
    request: Request,
    db: DbSession,
    store: StoreDep,
    season: Season,
    rnd: Round,
    session: SessionType,
) -> Response:
    service = _service(request, db, store)
    return await _rendered(
        request, service, (season, rnd, session), "circuit", lambda sid: service.circuit(sid)
    )


@router.get(
    "/{season}/{rnd}/{session}/path",
    responses={200: {"model": PathOut}, **PROCESSING},
    dependencies=[Depends(rate_limit(120, 60))],
    operation_id="getTelemetryPath",
)
async def path(
    request: Request,
    db: DbSession,
    store: StoreDep,
    season: Season,
    rnd: Round,
    session: SessionType,
    driver: Annotated[str, Query(pattern=r"^[a-z0-9_]{2,40}$")],
    lap: Annotated[int, Query(ge=1, le=999)],
) -> Response:
    service = _service(request, db, store)
    return await _rendered(
        request,
        service,
        (season, rnd, session),
        f"path/{driver}/{lap}",
        lambda sid: service.path(sid, driver, lap),
    )


@router.get(
    "/{season}/{rnd}/{session}/corners",
    responses={200: {"model": CornersOut}, **PROCESSING},
    dependencies=[Depends(rate_limit(120, 60))],
    operation_id="compareTelemetryCorners",
)
async def corners(
    request: Request,
    db: DbSession,
    store: StoreDep,
    season: Season,
    rnd: Round,
    session: SessionType,
    a: Annotated[str, Query(max_length=50)],
    b: Annotated[str, Query(max_length=50)],
) -> Response:
    lap_a, lap_b = parse_lap_ref(a, "a"), parse_lap_ref(b, "b")
    service = _service(request, db, store)
    return await _rendered(
        request,
        service,
        (season, rnd, session),
        f"corners/{a}/{b}",
        lambda sid: service.corners(sid, lap_a, lap_b),
    )
