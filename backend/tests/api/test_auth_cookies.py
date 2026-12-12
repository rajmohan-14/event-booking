"""Signing in sets the browser session cookies (ADR-023, step 1 of cookie authentication).

The SPA keeps no token in JavaScript: the access token travels in an HttpOnly cookie that
scripts cannot read, and a separate, readable CSRF cookie lets the SPA prove that a request
comes from our own pages (enforced in a later step). API clients are unaffected: the token
is still returned in the body for use as a Bearer token.

The cookie names are part of the contract with the frontend, so they are written out here.
With Secure cookies (the default, and required in production) they carry the __Host- prefix:
a browser accepts such a cookie only if it is Secure, has Path=/ and no Domain, so no other
site - not even a sibling subdomain - can set or overwrite it. Plain-HTTP development cannot
use the prefix (it requires Secure), so there the names have no prefix.
"""

from http.cookies import Morsel

import pytest
from fastapi.testclient import TestClient

from tests.helpers import DEFAULT_PASSWORD, register, set_cookies

LOGIN = "/api/auth/login"
REGISTER = "/api/auth/register"
SESSION_COOKIE = "__Host-access_token"
CSRF_COOKIE = "__Host-csrf_token"
PLAIN_SESSION_COOKIE = "access_token"  # COOKIE_SECURE=false only
PLAIN_CSRF_COOKIE = "csrf_token"
TOKEN_LIFETIME_SECONDS = 60 * 60


def _login(
    client: TestClient, email: str = "raj@example.com"
) -> tuple[dict[str, Morsel[str]], str]:
    response = client.post(LOGIN, json={"email": email, "password": DEFAULT_PASSWORD})
    assert response.status_code == 200, response.text
    return set_cookies(response), response.json()["access_token"]


def _assert_session_cookie(cookie: Morsel[str], body_token: str) -> None:
    assert cookie.value == body_token
    assert cookie["httponly"] is True  # scripts cannot read it, so XSS cannot steal it
    assert cookie["secure"] is True
    assert cookie["samesite"] == "lax"
    assert cookie["path"] == "/"
    assert cookie["domain"] == ""  # host-only, as __Host- requires
    assert cookie["max-age"] == str(TOKEN_LIFETIME_SECONDS)  # gone when the token expires


def test_login_sets_an_http_only_session_cookie(client: TestClient) -> None:
    register(client)

    cookies, body_token = _login(client)

    _assert_session_cookie(cookies[SESSION_COOKIE], body_token)


def test_registration_signs_the_new_user_in_with_the_same_cookie(client: TestClient) -> None:
    response = client.post(
        REGISTER,
        json={"email": "new@example.com", "password": DEFAULT_PASSWORD, "full_name": "New"},
    )

    assert response.status_code == 201
    _assert_session_cookie(set_cookies(response)[SESSION_COOKIE], response.json()["access_token"])


def test_login_sets_a_readable_csrf_cookie_alongside(client: TestClient) -> None:
    register(client)

    cookies, body_token = _login(client)

    csrf = cookies[CSRF_COOKIE]
    assert len(csrf.value) >= 32
    assert csrf.value != body_token
    assert not csrf["httponly"]  # the SPA must read it to echo it in a header
    assert csrf["secure"] is True
    assert csrf["samesite"] == "lax"
    assert csrf["path"] == "/"
    assert csrf["domain"] == ""
    assert csrf["max-age"] == str(TOKEN_LIFETIME_SECONDS)


def test_each_session_gets_its_own_csrf_value(client: TestClient) -> None:
    register(client, email="raj@example.com")
    register(client, email="meera@example.com", full_name="Meera")

    raj, _ = _login(client, "raj@example.com")
    meera, _ = _login(client, "meera@example.com")

    assert raj[CSRF_COOKIE].value != meera[CSRF_COOKIE].value


def test_the_body_still_carries_the_token_for_api_clients(client: TestClient) -> None:
    register(client)

    response = client.post(LOGIN, json={"email": "raj@example.com", "password": DEFAULT_PASSWORD})

    assert response.json()["token_type"] == "bearer"
    assert response.json()["access_token"]


@pytest.mark.parametrize(
    "body",
    [
        {"email": "raj@example.com", "password": "wrong password"},
        {"email": "nobody@example.com", "password": DEFAULT_PASSWORD},
        {"email": "raj@example.com"},
    ],
    ids=["wrong-password", "unknown-email", "invalid-body"],
)
def test_a_failed_login_sets_no_cookies(client: TestClient, body: dict[str, str]) -> None:
    register(client)

    response = client.post(LOGIN, json=body)

    assert response.status_code in (401, 422)
    assert set_cookies(response) == {}


def test_a_failed_registration_sets_no_cookies(client: TestClient) -> None:
    register(client)

    duplicate = client.post(
        REGISTER,
        json={"email": "raj@example.com", "password": DEFAULT_PASSWORD, "full_name": "Raj"},
    )

    assert duplicate.status_code == 409
    assert set_cookies(duplicate) == {}


def test_secure_can_be_turned_off_for_local_plain_http_development(
    plain_http_client: TestClient,
) -> None:
    register(plain_http_client)

    cookies, body_token = _login(plain_http_client)

    # No __Host- prefix: browsers reject it without Secure.
    assert set(cookies) == {PLAIN_SESSION_COOKIE, PLAIN_CSRF_COOKIE}
    session, csrf = cookies[PLAIN_SESSION_COOKIE], cookies[PLAIN_CSRF_COOKIE]
    assert session.value == body_token
    for cookie in (session, csrf):
        assert not cookie["secure"]
        assert cookie["path"] == "/"
        assert cookie["domain"] == ""
        assert cookie["samesite"] == "lax"
        assert cookie["max-age"] == str(TOKEN_LIFETIME_SECONDS)
    assert session["httponly"] is True  # everything else is unchanged
    assert not csrf["httponly"]


def test_secure_cookies_use_only_the_prefixed_names(client: TestClient) -> None:
    register(client)

    cookies, _ = _login(client)

    assert set(cookies) == {SESSION_COOKIE, CSRF_COOKIE}


def test_the_api_tells_the_frontend_which_cookie_names_it_uses(
    client: TestClient, plain_http_client: TestClient
) -> None:
    # The SPA reads the CSRF cookie by name; asking the server means development and
    # production can never disagree about it. No sign-in needed: it is not a secret.
    client.cookies.clear()

    secure = client.get("/api/auth/cookie-names")
    plain = plain_http_client.get("/api/auth/cookie-names")

    assert secure.status_code == plain.status_code == 200
    assert secure.json() == {"access_token": SESSION_COOKIE, "csrf_token": CSRF_COOKIE}
    assert plain.json() == {"access_token": PLAIN_SESSION_COOKIE, "csrf_token": PLAIN_CSRF_COOKIE}
