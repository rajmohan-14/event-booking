"""The session cookie names and how they are cleared, per configuration (ADR-023).

Setting, reading and clearing must all use the same names, or a browser ends up holding a
cookie the server never reads or never deletes. Clearing has its own rule for __Host-
cookies: the deleting Set-Cookie must itself be Secure with Path=/ and no Domain, or the
browser ignores it and the session cookie survives.
"""

from http.cookies import Morsel, SimpleCookie

import pytest
from fastapi import Response

from app.api.cookies import clear_session_cookies, cookie_names
from app.core.config import Settings

SECURE_NAMES = ("__Host-access_token", "__Host-csrf_token")
PLAIN_NAMES = ("access_token", "csrf_token")


def _settings(*, secure: bool) -> Settings:
    return Settings(environment="test", cookie_secure=secure, _env_file=None)


def _set_cookies(response: Response) -> dict[str, Morsel[str]]:
    jar: SimpleCookie = SimpleCookie()
    for name, value in response.raw_headers:
        if name == b"set-cookie":
            jar.load(value.decode())
    return dict(jar)


@pytest.mark.parametrize(("secure", "names"), [(True, SECURE_NAMES), (False, PLAIN_NAMES)])
def test_the_names_follow_the_secure_setting(secure: bool, names: tuple[str, str]) -> None:
    active = cookie_names(_settings(secure=secure))

    assert (active.access_token, active.csrf_token) == names


@pytest.mark.parametrize(("secure", "names"), [(True, SECURE_NAMES), (False, PLAIN_NAMES)])
def test_clearing_expires_both_cookies_under_the_active_names(
    secure: bool, names: tuple[str, str]
) -> None:
    response = Response()

    clear_session_cookies(response, _settings(secure=secure))

    cleared = _set_cookies(response)
    assert set(cleared) == set(names)
    for cookie in cleared.values():
        assert cookie.value == ""
        assert cookie["max-age"] == "0"
        assert cookie["path"] == "/"
        assert cookie["domain"] == ""
        assert bool(cookie["secure"]) is secure
        assert cookie["samesite"] == "lax"
    assert cleared[names[0]]["httponly"] is True
