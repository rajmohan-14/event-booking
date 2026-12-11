"""The browser session cookies (ADR-023). Their names are part of the frontend contract."""

from fastapi import Response

from app.core.config import Settings
from app.core.csrf import csrf_token_for
from app.core.tokens import IssuedToken

SESSION_COOKIE = "access_token"
CSRF_COOKIE = "csrf_token"


def set_session_cookies(response: Response, token: IssuedToken, settings: Settings) -> None:
    """Sign the browser in: the token in an HttpOnly cookie, its CSRF token beside it.

    Both live exactly as long as the token. SameSite=Lax keeps the session cookie off
    cross-site POSTs and sub-requests, but still sends it when a user follows a link to us.
    """
    response.set_cookie(
        SESSION_COOKIE,
        token.access_token,
        max_age=token.expires_in,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,  # scripts cannot read it, so an XSS bug cannot steal the session
        samesite="lax",
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf_token_for(token.access_token, secret=settings.jwt_secret.get_secret_value()),
        max_age=token.expires_in,
        path="/",
        secure=settings.cookie_secure,
        httponly=False,  # the SPA reads it and echoes it in the X-CSRF-Token header
        samesite="lax",
    )
