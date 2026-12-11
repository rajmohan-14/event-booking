"""CSRF protection for state-changing requests authenticated by the session cookie (ADR-023).

The browser attaches the session cookie to requests that other sites trigger, so for a
POST, PUT, PATCH or DELETE the cookie alone does not show that our own page sent it. Such a
request must pass two checks:

1. Origin (defence in depth): if the browser sent an Origin header, it must be this
   server's own origin (same scheme, host and port) or one listed in TRUSTED_ORIGINS. A
   missing Origin header is not a failure: the token check below still applies.
2. Token (signed double-submit): an X-CSRF-Token header equal to both the CSRF cookie and
   the HMAC of the session token (app.core.csrf). Only our own pages can read the cookie;
   tying the value to the session means a token from another session, or a cookie planted
   by another site, never matches. Comparisons run in constant time.

Bearer-authenticated requests are not checked: browsers never add an Authorization header
by themselves. Every failure is the same 403 CSRF_FAILED; the log says which check failed,
never the token values.
"""

import hmac
import logging

from fastapi import Request

from app.api.cookies import cookie_names
from app.core.config import Settings
from app.core.csrf import csrf_token_for
from app.core.errors import ForbiddenError

CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})

logger = logging.getLogger(__name__)


class CsrfFailedError(ForbiddenError):
    code = "CSRF_FAILED"

    def __init__(self) -> None:
        # One message for every cause, as for INVALID_TOKEN.
        super().__init__("This request could not be verified. Reload the page and try again.")


def require_csrf(request: Request, session_token: str, settings: Settings) -> None:
    """Raise :class:`CsrfFailedError` unless a cookie-authenticated request may proceed."""
    if request.method in SAFE_METHODS:
        return
    reason = _failure(request, session_token, settings)
    if reason is not None:
        logger.warning(
            "CSRF check failed: %s",
            reason,
            extra={"method": request.method, "path": request.url.path},
        )
        raise CsrfFailedError()


def _failure(request: Request, session_token: str, settings: Settings) -> str | None:
    origin = request.headers.get("origin")
    if origin is not None and not _is_trusted(origin, request, settings):
        return "the Origin is not allowed"

    submitted = request.headers.get(CSRF_HEADER, "")
    cookie = request.cookies.get(cookie_names(settings).csrf_token, "")
    if not submitted:
        return "no X-CSRF-Token header"
    if not cookie:
        return "no CSRF cookie"

    expected = csrf_token_for(session_token, secret=settings.jwt_secret.get_secret_value())
    # Bytes, not str: compare_digest rejects non-ASCII strings, and a header can hold any
    # byte. Both comparisons always run, so timing does not reveal which one failed.
    header_matches_cookie = hmac.compare_digest(submitted.encode(), cookie.encode())
    header_matches_session = hmac.compare_digest(submitted.encode(), expected.encode())
    if not header_matches_cookie:
        return "the X-CSRF-Token header does not match the CSRF cookie"
    if not header_matches_session:
        return "the CSRF token does not belong to this session"
    return None


def _is_trusted(origin: str, request: Request, settings: Settings) -> bool:
    own = f"{request.url.scheme}://{request.url.netloc}"
    allowed = {own.lower(), *(trusted.lower() for trusted in settings.trusted_origins)}
    return origin.lower() in allowed
