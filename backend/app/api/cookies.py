"""The browser session cookies (ADR-023). Their names are part of the frontend contract.

With Secure cookies the names carry the __Host- prefix. A browser stores a __Host- cookie
only if it is Secure, has Path=/ and no Domain, so no other site - not even a sibling
subdomain - can set or overwrite it ("cookie tossing"). Plain-HTTP development cannot use
the prefix (it requires Secure), so there the names have none.

Setting, reading and clearing all take their names from cookie_names(), so they cannot
disagree; GET /api/auth/cookie-names tells the frontend the same names.
"""

from dataclasses import dataclass

from fastapi import Response

from app.core.config import Settings
from app.core.csrf import csrf_token_for
from app.core.tokens import IssuedToken


@dataclass(frozen=True)
class CookieNames:
    access_token: str
    csrf_token: str


SECURE_COOKIE_NAMES = CookieNames("__Host-access_token", "__Host-csrf_token")
PLAIN_COOKIE_NAMES = CookieNames("access_token", "csrf_token")  # COOKIE_SECURE=false only


def cookie_names(settings: Settings) -> CookieNames:
    return SECURE_COOKIE_NAMES if settings.cookie_secure else PLAIN_COOKIE_NAMES


def set_session_cookies(response: Response, token: IssuedToken, settings: Settings) -> None:
    """Sign the browser in: the token in an HttpOnly cookie, its CSRF token beside it.

    Both live exactly as long as the token. SameSite=Lax keeps the session cookie off
    cross-site POSTs and sub-requests, but still sends it when a user follows a link to us.
    No Domain: the cookies are host-only, as __Host- requires.
    """
    names = cookie_names(settings)
    response.set_cookie(
        names.access_token,
        token.access_token,
        max_age=token.expires_in,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,  # scripts cannot read it, so an XSS bug cannot steal the session
        samesite="lax",
    )
    response.set_cookie(
        names.csrf_token,
        csrf_token_for(token.access_token, secret=settings.jwt_secret.get_secret_value()),
        max_age=token.expires_in,
        path="/",
        secure=settings.cookie_secure,
        httponly=False,  # the SPA reads it and echoes it in the X-CSRF-Token header
        samesite="lax",
    )


def clear_session_cookies(response: Response, settings: Settings) -> None:
    """Expire both session cookies (for logout).

    A browser applies a deletion only if it matches the cookie's name, Path and Domain,
    and for __Host- cookies only if it is itself Secure, so the attributes repeat those
    used when setting.
    """
    names = cookie_names(settings)
    for name, httponly in ((names.access_token, True), (names.csrf_token, False)):
        response.delete_cookie(
            name, path="/", secure=settings.cookie_secure, httponly=httponly, samesite="lax"
        )
