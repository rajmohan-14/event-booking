"""Signing in with the session cookie, and how it relates to the Authorization header
(ADR-023, step 2 of cookie authentication).

The rule: if the request has an Authorization header, that header alone decides. A valid
Bearer token wins over the cookie; an invalid, expired or malformed header is a 401 even
when a perfectly good cookie is also present. Only a request with no Authorization header
at all is authenticated by the cookie. Otherwise a stale or broken header could be silently
"rescued" by the cookie, and a request would act as a different user than the one it named.

With Secure cookies the session cookie is __Host-access_token. The server reads only that
name, so an unprefixed access_token cookie planted from a sibling subdomain (which browsers
allow, unlike a __Host- one) is ignored rather than mistaken for the session.

CSRF protection for cookie-authenticated writes is a separate, later step.
"""

import uuid
from datetime import timedelta
from typing import Any

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.clock import FixedClock
from app.models import User
from tests.helpers import bearer, promote_to_admin, register, sign_in

ME = "/api/auth/me"
ADMIN_SUMMARY = "/api/admin/summary"
SESSION_COOKIE = "__Host-access_token"
PLAIN_SESSION_COOKIE = "access_token"  # COOKIE_SECURE=false only


def _browser_session(client: TestClient, token: str) -> None:
    """Make the client hold exactly this session cookie, and nothing else."""
    client.cookies.clear()
    client.cookies.set(SESSION_COOKIE, token)


def _forged(user_id: str) -> str:
    return jwt.encode(
        {"sub": user_id, "iat": 1, "exp": 9999999999},
        "an-attackers-secret-that-is-32-characters!",
        algorithm="HS256",
    )


def _assert_rejected(response: Any, code: str) -> None:
    assert response.status_code == 401
    assert response.json()["code"] == code
    assert response.headers["www-authenticate"] == "Bearer"


# --- The cookie on its own -------------------------------------------------------------


def test_the_session_cookie_alone_signs_the_user_in(client: TestClient) -> None:
    raj = register(client)
    _browser_session(client, raj["access_token"])

    response = client.get(ME)

    assert response.status_code == 200
    assert response.json() == raj["user"]


def test_the_cookie_from_registration_is_enough(client: TestClient) -> None:
    raj = register(client)  # the client keeps the cookies the response set

    assert client.get(ME).json()["id"] == raj["user"]["id"]


def test_an_admin_is_recognised_through_the_cookie(client: TestClient, db_session: Session) -> None:
    admin = register(client, email="admin@example.com")
    promote_to_admin(db_session, admin)  # the role is read from the database, not the token
    _browser_session(client, admin["access_token"])

    assert client.get(ADMIN_SUMMARY).status_code == 200


def test_a_customer_cookie_is_not_an_admin(client: TestClient) -> None:
    customer = register(client)
    _browser_session(client, customer["access_token"])

    response = client.get(ADMIN_SUMMARY)

    assert response.status_code == 403
    assert response.json()["code"] == "ADMIN_REQUIRED"


def test_no_header_and_no_cookie_is_not_authenticated(client: TestClient) -> None:
    client.cookies.clear()

    _assert_rejected(client.get(ME), "NOT_AUTHENTICATED")


def test_an_empty_session_cookie_is_not_authenticated(client: TestClient) -> None:
    _browser_session(client, "")

    _assert_rejected(client.get(ME), "NOT_AUTHENTICATED")


@pytest.mark.parametrize("kind", ["garbage", "forged"])
def test_an_invalid_session_cookie_is_rejected(client: TestClient, kind: str) -> None:
    user_id = register(client)["user"]["id"]
    _browser_session(client, "not.a.jwt" if kind == "garbage" else _forged(user_id))

    _assert_rejected(client.get(ME), "INVALID_TOKEN")


def test_the_session_cookie_expires_with_its_token(client: TestClient, clock: FixedClock) -> None:
    register(client)

    clock.advance(timedelta(minutes=59))
    still_valid = client.get(ME)
    clock.advance(timedelta(minutes=2))
    expired = client.get(ME)

    assert still_valid.status_code == 200
    _assert_rejected(expired, "INVALID_TOKEN")


def test_the_cookie_of_a_deleted_user_stops_working(
    client: TestClient, db_session: Session
) -> None:
    raj = register(client)
    db_session.execute(delete(User).where(User.id == uuid.UUID(raj["user"]["id"])))
    db_session.commit()

    _assert_rejected(client.get(ME), "INVALID_TOKEN")


# --- The Authorization header decides whenever it is present ---------------------------


@pytest.fixture
def raj_in_the_browser(client: TestClient) -> dict[str, Any]:
    """Raj is signed in through the cookie; every test below also sends a header."""
    raj = register(client, email="raj@example.com")
    _browser_session(client, raj["access_token"])
    return raj


def test_a_valid_bearer_token_wins_over_the_cookie(
    client: TestClient, raj_in_the_browser: dict[str, Any]
) -> None:
    meera = register(client, email="meera@example.com", full_name="Meera")
    _browser_session(client, raj_in_the_browser["access_token"])

    response = client.get(ME, headers=bearer(meera["access_token"]))

    assert response.json()["id"] == meera["user"]["id"]


def test_the_bearer_scheme_name_is_still_case_insensitive(
    client: TestClient, raj_in_the_browser: dict[str, Any]
) -> None:
    meera = register(client, email="meera@example.com", full_name="Meera")
    _browser_session(client, raj_in_the_browser["access_token"])

    response = client.get(ME, headers={"Authorization": f"bearer {meera['access_token']}"})

    assert response.json()["id"] == meera["user"]["id"]


@pytest.mark.parametrize("kind", ["garbage", "forged"])
def test_an_invalid_bearer_token_never_falls_back_to_the_cookie(
    client: TestClient, raj_in_the_browser: dict[str, Any], kind: str
) -> None:
    token = "not.a.jwt" if kind == "garbage" else _forged(raj_in_the_browser["user"]["id"])

    _assert_rejected(client.get(ME, headers=bearer(token)), "INVALID_TOKEN")


def test_an_expired_bearer_token_never_falls_back_to_the_cookie(
    client: TestClient, clock: FixedClock
) -> None:
    old_token = register(client)["access_token"]
    clock.advance(timedelta(minutes=61))
    sign_in(client, "raj@example.com")  # a fresh login: the client now holds a valid cookie
    assert client.get(ME).status_code == 200

    _assert_rejected(client.get(ME, headers=bearer(old_token)), "INVALID_TOKEN")


def test_a_deleted_users_bearer_token_never_falls_back_to_the_cookie(
    client: TestClient, db_session: Session, raj_in_the_browser: dict[str, Any]
) -> None:
    gone = register(client, email="gone@example.com", full_name="Gone")
    _browser_session(client, raj_in_the_browser["access_token"])
    db_session.execute(delete(User).where(User.id == uuid.UUID(gone["user"]["id"])))
    db_session.commit()

    _assert_rejected(client.get(ME, headers=bearer(gone["access_token"])), "INVALID_TOKEN")


@pytest.mark.parametrize(
    "authorization",
    [
        "Basic cmFqOnNlY3JldA==",
        "Bearer ",
        "Bearer",
        "",
        "Token {token}",
        "{token}",
    ],
    ids=[
        "basic scheme",
        "empty bearer",
        "bearer without token",
        "empty header",
        "valid token under another scheme",
        "valid token without a scheme",
    ],
)
def test_a_malformed_or_unsupported_header_is_rejected_not_replaced_by_the_cookie(
    client: TestClient, raj_in_the_browser: dict[str, Any], authorization: str
) -> None:
    # Same answer as without a cookie (test_current_user.py): the header was not usable.
    value = authorization.format(token=raj_in_the_browser["access_token"])

    response = client.get(ME, headers={"Authorization": value})

    _assert_rejected(response, "NOT_AUTHENTICATED")


# --- Only the configured name counts: planted cookies are ignored ----------------------


def test_in_secure_mode_an_unprefixed_session_cookie_is_ignored(client: TestClient) -> None:
    # Even holding a valid token: a sibling subdomain could have set it.
    raj = register(client)
    client.cookies.clear()
    client.cookies.set(PLAIN_SESSION_COOKIE, raj["access_token"])

    _assert_rejected(client.get(ME), "NOT_AUTHENTICATED")


@pytest.mark.parametrize("planted_first", [True, False], ids=["planted first", "planted last"])
def test_a_planted_unprefixed_cookie_cannot_displace_the_real_session(
    client: TestClient, planted_first: bool
) -> None:
    # Cookie tossing: an attacker signs the victim's browser into the attacker's account by
    # adding a Domain cookie for the whole site. Browsers send both cookies, in either order.
    attacker = register(client, email="attacker@example.com", full_name="Mallory")
    victim = register(client, email="victim@example.com", full_name="Victim")
    planted = f"{PLAIN_SESSION_COOKIE}={attacker['access_token']}"
    real = f"{SESSION_COOKIE}={victim['access_token']}"
    client.cookies.clear()

    header = f"{planted}; {real}" if planted_first else f"{real}; {planted}"
    response = client.get(ME, headers={"Cookie": header})

    assert response.json()["id"] == victim["user"]["id"]


def test_in_plain_http_development_the_unprefixed_cookie_signs_in(
    plain_http_client: TestClient,
) -> None:
    raj = register(plain_http_client)  # the client keeps the unprefixed cookies

    assert plain_http_client.get(ME).json()["id"] == raj["user"]["id"]


def test_in_plain_http_development_a_prefixed_cookie_is_not_read(
    plain_http_client: TestClient,
) -> None:
    raj = register(plain_http_client)
    plain_http_client.cookies.clear()
    plain_http_client.cookies.set(SESSION_COOKIE, raj["access_token"])

    _assert_rejected(plain_http_client.get(ME), "NOT_AUTHENTICATED")
