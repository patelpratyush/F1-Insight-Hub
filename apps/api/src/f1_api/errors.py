import asyncpg  # type: ignore[import-untyped]
import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from starlette.exceptions import HTTPException as StarletteHTTPException

PROBLEM = "application/problem+json"
RETRY_AFTER_S = 30

log = structlog.get_logger()


class ProblemError(Exception):
    def __init__(
        self,
        status: int,
        title: str,
        detail: str | None = None,
        type_: str = "about:blank",
        extra: dict[str, object] | None = None,
    ) -> None:
        self.status, self.title, self.detail, self.type_ = status, title, detail, type_
        self.headers: dict[str, str] = {}
        self.extra = extra  # additional problem members, e.g. a machine-readable `code`


def _problem(
    request: Request,
    status: int,
    title: str,
    detail: str | None,
    type_: str = "about:blank",
    extra: dict[str, object] | None = None,
) -> JSONResponse:
    body: dict[str, object] = {
        "type": type_,
        "title": title,
        "status": status,
        "detail": detail,
        "instance": request.url.path,
        "request_id": getattr(request.state, "request_id", None),
    }
    if extra:
        body.update(extra)
    return JSONResponse(body, status_code=status, media_type=PROBLEM)


def _database_is_down(exc: DBAPIError) -> bool:
    """A lost connection, or Postgres starting, stopping or full. Not a faulty query."""
    state = getattr(exc.orig, "sqlstate", None) or ""
    return exc.connection_invalidated or state.startswith(("08", "53", "57P"))


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ProblemError)
    async def _problem_error(request: Request, exc: ProblemError) -> JSONResponse:
        resp = _problem(request, exc.status, exc.title, exc.detail, exc.type_, exc.extra)
        for k, v in getattr(exc, "headers", {}).items():
            resp.headers[k] = v
        return resp

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _problem(request, exc.status_code, str(exc.detail), None)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()]
        return _problem(
            request, 422, "Validation error", "Request validation failed", extra={"errors": errors}
        )

    def unavailable(request: Request, exc: Exception) -> JSONResponse:
        """An outage that passes: 503 with Retry-After. A feature that is off sends none."""
        log.warning("dependency_unavailable", error=type(exc).__name__)
        resp = _problem(
            request,
            503,
            "Temporarily unavailable",
            "Our data can't be reached right now. Please try again in a minute.",
        )
        resp.headers["Retry-After"] = str(RETRY_AFTER_S)
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.exception_handler(DBAPIError)
    async def _database(request: Request, exc: DBAPIError) -> JSONResponse:
        if not _database_is_down(exc):
            raise exc  # a bug: logged and answered as a 500 below
        return unavailable(request, exc)

    # Connecting fails with asyncpg's or the system's own errors; so does reading a telemetry file.
    for kind in (
        OSError,
        PoolTimeoutError,
        asyncpg.PostgresConnectionError,
        asyncpg.CannotConnectNowError,
        asyncpg.TooManyConnectionsError,
    ):

        @app.exception_handler(kind)
        async def _unreachable(request: Request, exc: Exception) -> JSONResponse:
            if isinstance(exc, FileNotFoundError | PermissionError):
                raise exc  # about our own disk, so a bug
            return unavailable(request, exc)

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        return _problem(request, 500, "Internal server error", None)
