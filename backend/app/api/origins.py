"""Which browser Origins may send state-changing requests (ADR-023).

Shared by the CSRF check on cookie-authenticated writes (app.api.csrf_protection) and by
any other rule that needs to recognise our own pages.

An Origin is allowed if it is this server's own origin or one listed in TRUSTED_ORIGINS.
Comparison is case-insensitive and exact: scheme, host and port must all match.
"""

from fastapi import Request

from app.core.config import Settings


def own_origin(request: Request) -> str:
    """This server's origin as the request reached it (scheme, host and port)."""
    return f"{request.url.scheme}://{request.url.netloc}"


def is_allowed_origin(origin: str, request: Request, settings: Settings) -> bool:
    allowed = {own_origin(request).lower(), *(o.lower() for o in settings.trusted_origins)}
    return origin.lower() in allowed
