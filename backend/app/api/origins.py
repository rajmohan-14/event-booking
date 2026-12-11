"""Which browser Origins may send state-changing requests (ADR-023).

Shared by the CSRF check on cookie-authenticated writes (app.api.csrf_protection) and by
any other rule that needs to recognise our own pages.

An Origin is allowed if it is this server's own origin or one listed in TRUSTED_ORIGINS.
Comparison is case-insensitive and exact: scheme, host and port must all match.

Our own origin is PUBLIC_ORIGIN when it is set (required in production): then nothing in
the request - Host, X-Forwarded-*, the address the proxy used - can change it. Without it
(development, tests) it is the request's scheme and Host; the scheme reflects
X-Forwarded-Proto only from TRUSTED_PROXIES (see app.main).
"""

from fastapi import Request

from app.core.config import Settings


def own_origin(request: Request, settings: Settings) -> str:
    """This server's origin: PUBLIC_ORIGIN, or else as the request reached it."""
    if settings.public_origin is not None:
        return settings.public_origin
    return f"{request.url.scheme}://{request.url.netloc}"


def is_allowed_origin(origin: str, request: Request, settings: Settings) -> bool:
    allowed = {
        own_origin(request, settings).lower(),
        *(o.lower() for o in settings.trusted_origins),
    }
    return origin.lower() in allowed
