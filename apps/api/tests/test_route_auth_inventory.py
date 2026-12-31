from collections.abc import Iterable, Iterator

from f1_api.auth.jwt import current_principal
from f1_api.config import Settings
from f1_api.main import create_app
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from starlette.routing import BaseRoute

PUBLIC_WRITE_ALLOWLIST = {
    ("POST", "/v1/notifications/unsubscribe"),  # RFC 8058 one-click, signed token
    ("POST", "/v1/strategy/simulate"),  # public compute (Phase 3 plan), no user data, 20/min/IP
    ("POST", "/v1/strategy/timeline"),  # public compute, stores nothing, 120/min/IP
}
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _api_routes(routes: Iterable[BaseRoute]) -> Iterator[APIRoute]:
    """FastAPI >= 0.16x wraps included routers; their APIRoutes keep the full path."""
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        elif (inner := getattr(route, "original_router", None)) is not None:
            yield from _api_routes(inner.routes)


def _authenticates(call: object) -> bool:
    return call is current_principal or getattr(call, "__qualname__", "").startswith(
        "reauth_principal."
    )


def _requires_principal(dep: Dependant) -> bool:
    return _authenticates(dep.call) or any(_requires_principal(d) for d in dep.dependencies)


def test_every_write_route_requires_auth_except_allowlist() -> None:
    app = create_app(Settings())
    checked = 0
    for route in _api_routes(app.routes):
        for method in (route.methods or set()) & WRITE_METHODS:
            if (method, route.path) in PUBLIC_WRITE_ALLOWLIST:
                continue
            assert _requires_principal(route.dependant), (method, route.path)
            checked += 1
    assert checked >= 6  # favorites + notifications writes; guards against an empty walk


def test_allowlisted_public_writes_exist() -> None:
    app = create_app(Settings())
    routes = {(m, r.path) for r in _api_routes(app.routes) for m in r.methods or ()}
    assert routes >= PUBLIC_WRITE_ALLOWLIST


def _rate_limited(dep: Dependant) -> bool:
    name = getattr(dep.call, "__qualname__", "")
    return name.startswith(("rate_limit.", "user_rate_limit.")) or any(
        _rate_limited(d) for d in dep.dependencies
    )


def test_every_signed_in_route_is_rate_limited() -> None:
    app = create_app(Settings())
    signed_in = [r for r in _api_routes(app.routes) if _requires_principal(r.dependant)]
    assert signed_in
    assert [r.path for r in signed_in if not _rate_limited(r.dependant)] == []
