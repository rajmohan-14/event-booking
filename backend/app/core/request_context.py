"""Per-request correlation id.

Every request gets an id that is returned in the ``X-Request-ID`` header, included in error
bodies and attached to log lines, so a user's error report can be matched to server logs.

This is a pure ASGI middleware rather than Starlette's ``BaseHTTPMiddleware``, which has
known problems with context variables and streaming responses (ADR-018).
"""

import logging
import re
import time
import uuid
from contextvars import ContextVar

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

REQUEST_ID_HEADER = "X-Request-ID"
_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

# Read by the logging filter; "-" outside a request (startup, background work).
request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


def _resolve_request_id(scope: Scope) -> str:
    """Use the client's id if it is safe to log verbatim, otherwise generate one."""
    for name, value in scope.get("headers", []):
        if name == b"x-request-id":
            candidate: str = value.decode("latin-1")
            if _SAFE_REQUEST_ID.match(candidate):
                return candidate
            break
    return uuid.uuid4().hex


class RequestIdMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _resolve_request_id(scope)
        # Stored on the scope as well, so handlers outside this middleware (the 500 handler
        # runs in Starlette's outermost ServerErrorMiddleware) can still read it.
        scope.setdefault("state", {})["request_id"] = request_id
        token = request_id_var.set(request_id)

        async def send_with_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            request_id_var.reset(token)


access_logger = logging.getLogger("app.access")


class AccessLogMiddleware:
    """Log one line per request: method, path, status and duration.

    Must run inside :class:`RequestIdMiddleware` so the request id is already set.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = time.perf_counter()
        status_code = 500  # if the app raises before responding, the client will get a 500

        async def capture_status(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, capture_status)
        finally:
            access_logger.info(
                "%s %s %s",
                scope["method"],
                scope["path"],
                status_code,
                extra={
                    "method": scope["method"],
                    "path": scope["path"],
                    "status_code": status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                    "request_id": request_id_var.get(),
                },
            )
