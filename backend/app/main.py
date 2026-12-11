"""Application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI

from app.api import admin, auth, bookings, events, health
from app.core.clock import Clock, SystemClock
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.request_context import AccessLogMiddleware, RequestIdMiddleware
from app.core.tokens import TokenService
from app.db.session import build_engine, build_session_factory


def create_app(settings: Settings | None = None, clock: Clock | None = None) -> FastAPI:
    """Build a configured FastAPI application.

    Taking ``settings`` and ``clock`` as arguments (rather than reading globals) lets tests
    create an app bound to the test database, or pinned to a chosen moment in time.
    """
    settings = settings or get_settings()
    clock = clock or SystemClock()
    configure_logging(settings.log_level)
    engine = build_engine(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        engine.dispose()  # close pooled connections on shutdown

    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = build_session_factory(engine)
    app.state.clock = clock
    app.state.token_service = TokenService(
        secret=settings.jwt_secret.get_secret_value(),
        ttl=timedelta(minutes=settings.access_token_ttl_minutes),
        clock=clock,
    )

    # Middleware added last runs first: the request id must exist before access logging.
    app.add_middleware(AccessLogMiddleware)
    app.add_middleware(RequestIdMiddleware)
    register_error_handlers(app)

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(events.router)
    app.include_router(bookings.router)
    app.include_router(admin.router)
    return app


app = create_app()
