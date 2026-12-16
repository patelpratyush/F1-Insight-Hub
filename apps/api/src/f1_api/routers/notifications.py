from typing import Annotated
from urllib.parse import parse_qs

from f1_core.notifications.events import EVENT_TYPES
from f1_core.notifications.preferences import verify_unsubscribe
from f1_core.notifications.push import canonical_push_endpoint
from fastapi import APIRouter, Depends, Request, Response

from f1_api.auth.jwt import Principal
from f1_api.config import Settings
from f1_api.deps import DbSession
from f1_api.errors import ProblemError
from f1_api.middleware.rate_limit import rate_limit, user_rate_limit
from f1_api.schemas.notifications import (
    NotificationPrefsIn,
    NotificationPrefsOut,
    PushSubscribe,
    PushUnsubscribe,
    UnsubscribeResult,
    VapidKey,
)
from f1_api.services.notifications import (
    MAX_PUSH_SUBSCRIPTIONS,
    NotificationsService,
    PushLimitError,
)

router = APIRouter(prefix="/v1/notifications", tags=["notifications"])
# Per user, not per IP: server-side web calls share one address. Public routes stay per IP.
User = Annotated[Principal, Depends(user_rate_limit(120, 60))]
PER_IP = [Depends(rate_limit(120, 60))]
GENERIC = UnsubscribeResult(detail="If the link was valid, you are unsubscribed.")
MAX_TOKEN_BODY = 4096


def _settings(request: Request) -> Settings:
    cfg: Settings = request.app.state.settings
    return cfg


Cfg = Annotated[Settings, Depends(_settings)]


async def _out(svc: NotificationsService, user_id: str, cfg: Settings) -> NotificationPrefsOut:
    prefs = await svc.get_prefs(user_id)
    return NotificationPrefsOut(
        **prefs.model_dump(),
        email_available=cfg.email_provider == "resend" and await svc.email_verified(user_id),
        push_available=bool(cfg.vapid_public_key),
    )


@router.get("/prefs", response_model=NotificationPrefsOut, operation_id="getNotificationPrefs")
async def get_prefs(db: DbSession, user: User, cfg: Cfg) -> NotificationPrefsOut:
    return await _out(NotificationsService(db), user.user_id, cfg)


@router.put("/prefs", response_model=NotificationPrefsOut, operation_id="putNotificationPrefs")
async def put_prefs(
    db: DbSession, user: User, cfg: Cfg, body: NotificationPrefsIn
) -> NotificationPrefsOut:
    svc = NotificationsService(db)
    await svc.put_prefs(user.user_id, body)
    return await _out(svc, user.user_id, cfg)


@router.post("/push/subscribe", status_code=204, operation_id="subscribePush")
async def subscribe_push(db: DbSession, user: User, cfg: Cfg, body: PushSubscribe) -> Response:
    # The worker POSTs to stored endpoints: store only the canonical form of a known push
    # service URL, so api and worker parse the same string the same way (SSRF guard).
    endpoint = canonical_push_endpoint(body.endpoint, tuple(cfg.push_extra_hosts))
    if endpoint is None:
        raise ProblemError(422, "Validation error", "endpoint is not a known push service")
    try:
        await NotificationsService(db).subscribe(
            user.user_id, body.model_copy(update={"endpoint": endpoint})
        )
    except PushLimitError as exc:
        raise ProblemError(
            409, "Conflict", f"At most {MAX_PUSH_SUBSCRIPTIONS} push subscriptions"
        ) from exc
    return Response(status_code=204)


@router.delete("/push/subscribe", status_code=204, operation_id="unsubscribePush")
async def unsubscribe_push(db: DbSession, user: User, cfg: Cfg, body: PushUnsubscribe) -> Response:
    endpoint = canonical_push_endpoint(body.endpoint, tuple(cfg.push_extra_hosts))
    await NotificationsService(db).unsubscribe(user.user_id, endpoint or body.endpoint)
    return Response(status_code=204)


@router.get("/vapid-key", response_model=VapidKey, dependencies=PER_IP, operation_id="getVapidKey")
async def get_vapid_key(cfg: Cfg) -> VapidKey:
    return VapidKey(public_key=cfg.vapid_public_key or None)


@router.post(
    "/unsubscribe",
    response_model=UnsubscribeResult,
    dependencies=PER_IP,
    operation_id="oneClickUnsubscribe",
)
async def one_click_unsubscribe(request: Request, db: DbSession, cfg: Cfg) -> UnsubscribeResult:
    """RFC 8058 one-click: public, token from the form body or ?token=. Always the same
    answer, so the response never reveals whether a token or user exists."""
    raw = await request.body()
    form = parse_qs(raw[:MAX_TOKEN_BODY].decode("utf-8", "replace"))
    token = (form.get("token") or [request.query_params.get("token", "")])[0]
    claims = verify_unsubscribe(token[:MAX_TOKEN_BODY], cfg.unsubscribe_secret)
    if claims is not None and claims[1] in EVENT_TYPES:
        await NotificationsService(db).disable_topic(*claims)
    return GENERIC
