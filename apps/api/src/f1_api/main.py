from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from f1_core.telemetry.circuit import Circuit
from f1_core.telemetry.resample import ResampledLap
from f1_db.session import make_engine, make_session_factory
from f1_db.storage import ObjectStore
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from redis.asyncio import Redis

from f1_api.ai import make_explainer
from f1_api.auth.jwt import JwtVerifier
from f1_api.cache import AsyncLRU
from f1_api.config import Settings, get_settings
from f1_api.errors import install_error_handlers
from f1_api.local_redis import LocalRedis
from f1_api.logging_setup import configure_logging
from f1_api.middleware.request_id import RequestIdMiddleware
from f1_api.middleware.security_headers import SecurityHeadersMiddleware
from f1_api.routers import (
    account,
    calendar,
    drivers,
    fantasy_admin,
    fantasy_teams,
    favorites,
    health,
    leaderboards,
    leagues,
    live,
    me,
    meta,
    news,
    notifications,
    predictions,
    races,
    search,
    standings,
    strategy,
    strategy_history,
    teams,
    telemetry,
)
from f1_api.telemetry import instrument_engine, setup_telemetry


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = make_engine(
            cfg.database_url, pool_size=cfg.db_pool_size, max_overflow=cfg.db_pool_size
        )
        instrument_engine(engine, cfg)
        app.state.engine = engine
        app.state.session_factory = make_session_factory(engine)
        app.state.redis = (
            Redis.from_url(cfg.redis_url, decode_responses=True) if cfg.redis_url else LocalRedis()
        )
        app.state.settings = cfg
        app.state.explainer = make_explainer(cfg, app.state.redis)
        app.state.trusted_proxy_hops = cfg.trusted_proxy_hops
        app.state.internal_proxy_secret = cfg.internal_proxy_secret
        app.state.verifier = JwtVerifier(cfg.auth_jwks_url, cfg.auth_issuer)
        app.state.store = (
            ObjectStore(
                cfg.s3_endpoint or None,
                cfg.s3_access_key,
                cfg.s3_secret_key,
                cfg.s3_bucket,
                # A reader is waiting: give up before the site does (8 s) and use its saved copy.
                connect_timeout=2,
                read_timeout=3,
                attempts=2,
            )
            if cfg.s3_bucket
            else None
        )
        app.state.lap_cache = AsyncLRU[ResampledLap](256)  # decoded Parquet shared by requests
        app.state.circuit_cache = AsyncLRU[Circuit](32)  # reference lines, ~0.3 s each to build
        app.state.simulation_cache = AsyncLRU[bytes](128)  # rendered simulation views (~30 KB)
        app.state.compare_cache = AsyncLRU[bytes](512)  # rendered compare bodies (~50 KB each)
        try:
            yield
        finally:
            await app.state.redis.aclose()
            await engine.dispose()

    configure_logging(cfg.environment)
    app = FastAPI(title="F1 Insight Hub API", version="1.0.0", lifespan=lifespan)
    setup_telemetry(app, cfg)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_origin_regex=cfg.cors_origin_regex or None,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["*"],
        expose_headers=["Retry-After"],
    )
    app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(SecurityHeadersMiddleware, hsts=cfg.environment == "production")
    install_error_handlers(app)
    app.include_router(health.router)
    app.include_router(standings.router)
    app.include_router(meta.router)
    app.include_router(me.router)
    app.include_router(calendar.router)
    app.include_router(races.router)
    app.include_router(drivers.router)
    app.include_router(teams.router)
    app.include_router(search.router)
    app.include_router(live.router)
    app.include_router(telemetry.router)
    app.include_router(strategy_history.router)
    app.include_router(predictions.router)
    app.include_router(strategy.router)
    app.include_router(fantasy_teams.router)
    app.include_router(leagues.router)
    app.include_router(leaderboards.router)
    app.include_router(fantasy_admin.router)
    app.include_router(news.router)
    app.include_router(favorites.router)
    app.include_router(notifications.router)
    app.include_router(account.router)
    return app
