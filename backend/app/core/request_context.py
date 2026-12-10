"""Per-request correlation id.

Every request gets an id that is returned in the ``X-Request-ID`` header, included in error
bodies and attached to log lines, so a user's error report can be matched to server logs.

This is a pure ASGI middleware rather than Starlette's ``BaseHTTPMiddleware``, which has
known problems with context variables and streaming responses (ADR-018).
"""

import re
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
