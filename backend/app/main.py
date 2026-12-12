"""Application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app.api import admin, auth, bookings, events, health
from app.api.docs import ProblemDetails
from app.api.frontend import mount_frontend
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
    if settings.trusted_proxies:
        # Added last, so it runs first: the scheme and client address are corrected before
        # anything reads them - and only for requests that come from a configured proxy.
        app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=settings.trusted_proxies)
    register_error_handlers(app)

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(events.router)
    app.include_router(bookings.router)
    app.include_router(admin.router)
    if settings.frontend_dist is not None:
        # Last, so every API route above it takes precedence over the app's catch-all route.
        mount_frontend(app, settings.frontend_dist)
    app.openapi = lambda: _openapi_with_problem_details(app)  # type: ignore[method-assign]
    return app


API_DESCRIPTION = (
    "Every error is an RFC 9457 problem-details body (application/problem+json) with a "
    "stable `code` and the `request_id` of the request. Each operation lists the errors "
    "it returns; any operation may also answer 500 INTERNAL_ERROR on an unexpected failure.\n\n"
    "Authentication: browsers use the HttpOnly session cookie set by register and login "
    "(names from GET /api/auth/cookie-names); POST, PUT, PATCH and DELETE made with it also "
    "need the X-CSRF-Token header (the CSRF cookie's value). API clients send "
    "Authorization: Bearer <access_token>, which needs no CSRF token. See "
    "docs/frontend-api-guide.md."
)


def _openapi_with_problem_details(app: FastAPI) -> dict[str, Any]:
    """FastAPI's generated document, plus the ProblemDetails schema the error responses
    reference (it is not a response_model of any route, so FastAPI would not include it).
    """
    if app.openapi_schema is None:
        document = get_openapi(
            title=app.title, version=app.version, description=API_DESCRIPTION, routes=app.routes
        )
        schema = ProblemDetails.model_json_schema(ref_template="#/components/schemas/{model}")
        schemas = document.setdefault("components", {}).setdefault("schemas", {})
        schemas.update(schema.pop("$defs", {}))
        schemas["ProblemDetails"] = schema
        app.openapi_schema = document
    return app.openapi_schema


app = create_app()
