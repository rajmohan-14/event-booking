"""Signing out of the browser session: POST /api/auth/logout (ADR-023).

The session cookie is HttpOnly, so the SPA cannot remove it itself; the server must expire
it. Logout is a state-changing request authenticated by that cookie, so it goes through
the same CSRF and Origin checks as any other: another site cannot sign a user out.

A Bearer token cannot be revoked (JWTs are stateless): logging out with one only clears
any cookies, and the token keeps working until it expires. That limit is pinned below.
"""

from http.cookies import Morsel

import pytest
from fastapi.testclient import TestClient

from tests.helpers import DEFAULT_PASSWORD, bearer, register, set_cookies

LOGOUT = "/api/auth/logout"
ME = "/api/auth/me"
SESSION_COOKIE = "__Host-access_token"
CSRF_COOKIE = "__Host-csrf_token"


def _browser_session(client: TestClient) -> str:
    register(client)
    client.cookies.clear()
    login = client.post(
        "/api/auth/login", json={"email": "raj@example.com", "password": DEFAULT_PASSWORD}
    )
    assert login.status_code == 200
    return client.cookies[CSRF_COOKIE]


def _assert_expired(cookie: Morsel[str], *, secure: bool) -> None:
    # A browser applies the deletion only if it repeats Path (and Secure for __Host-).
    assert cookie.value == ""
    assert cookie["max-age"] == "0"
    assert cookie["path"] == "/"
    assert cookie["domain"] == ""
    assert bool(cookie["secure"]) is secure


def test_logout_expires_both_session_cookies(client: TestClient) -> None:
    csrf = _browser_session(client)

    response = client.post(LOGOUT, headers={"X-CSRF-Token": csrf})

    assert response.status_code == 204
    cleared = set_cookies(response)
    assert set(cleared) == {SESSION_COOKIE, CSRF_COOKIE}
    for cookie in cleared.values():
        _assert_expired(cookie, secure=True)


def test_after_logout_the_browser_is_no_longer_signed_in(client: TestClient) -> None:
    csrf = _browser_session(client)

    client.post(LOGOUT, headers={"X-CSRF-Token": csrf})

    response = client.get(ME)  # the client dropped the expired cookies, as a browser does
    assert response.status_code == 401
    assert response.json()["code"] == "NOT_AUTHENTICATED"


def test_logout_without_the_csrf_token_is_refused_and_keeps_the_session(
    client: TestClient,
) -> None:
    _browser_session(client)

    response = client.post(LOGOUT)

    assert response.status_code == 403
    assert response.json()["code"] == "CSRF_FAILED"
    assert set_cookies(response) == {}
    assert client.get(ME).status_code == 200


def test_another_site_cannot_sign_the_user_out(client: TestClient) -> None:
    csrf = _browser_session(client)

    response = client.post(LOGOUT, headers={"X-CSRF-Token": csrf, "Origin": "https://evil.example"})

    assert response.status_code == 403
    assert response.json()["code"] == "CSRF_FAILED"
    assert client.get(ME).status_code == 200


def test_logout_needs_a_session(client: TestClient) -> None:
    client.cookies.clear()  # anonymous: no Authorization header and no session cookie

    response = client.post(LOGOUT)

    assert response.status_code == 401
    assert response.json()["code"] == "NOT_AUTHENTICATED"


def test_logout_with_a_bearer_token_succeeds_but_cannot_revoke_it(client: TestClient) -> None:
    token = register(client)["access_token"]
    client.cookies.clear()

    response = client.post(LOGOUT, headers=bearer(token))

    assert response.status_code == 204
    # Stateless JWT: the token stays valid until it expires (60 minutes at most).
    assert client.get(ME, headers=bearer(token)).status_code == 200


def test_plain_http_development_clears_the_unprefixed_cookies(
    plain_http_client: TestClient,
) -> None:
    register(plain_http_client)
    csrf = plain_http_client.cookies["csrf_token"]

    response = plain_http_client.post(LOGOUT, headers={"X-CSRF-Token": csrf})

    assert response.status_code == 204
    cleared = set_cookies(response)
    assert set(cleared) == {"access_token", "csrf_token"}
    for cookie in cleared.values():
        _assert_expired(cookie, secure=False)


@pytest.mark.parametrize("bad", ["", "not-the-token"])
def test_a_wrong_csrf_token_cannot_sign_out(client: TestClient, bad: str) -> None:
    _browser_session(client)

    response = client.post(LOGOUT, headers={"X-CSRF-Token": bad})

    assert response.status_code == 403
    assert client.get(ME).status_code == 200
