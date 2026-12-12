"""CSRF protection for state-changing requests made with the session cookie (ADR-023, step 3).

A browser attaches the session cookie to every request to our site, including ones another
site triggers, so a cookie alone cannot prove the user meant to send a request. A POST, PUT,
PATCH or DELETE authenticated by the cookie must therefore also carry an X-CSRF-Token
header that matches the CSRF cookie and the HMAC of the session token. Only our own pages
can read the CSRF cookie to copy it into the header.

As defence in depth, such a request must not come from a foreign Origin: if the browser
sends an Origin header, it must be our own origin or one listed in TRUSTED_ORIGINS (the
development proxy). Without an Origin header the token alone decides.

Every failure is 403 CSRF_FAILED, whatever the cause. Bearer requests are exempt: a browser
never adds an Authorization header by itself. GET and other safe methods are exempt: they do
not change state.
"""

import hmac
import logging
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.clock import FixedClock
from app.core.config import Settings
from app.main import create_app
from tests.helpers import (
    DEFAULT_PASSWORD,
    bearer,
    create_event,
    event_payload,
    promote_to_admin,
    register,
)

CSRF_HEADER = "X-CSRF-Token"
CSRF_COOKIE = "__Host-csrf_token"
OWN_ORIGIN = "https://testserver"
DEV_PROXY_ORIGIN = "http://localhost:5173"


# --- The world every test starts from --------------------------------------------------


@dataclass(frozen=True)
class World:
    admin_email: str
    admin_token: str
    customer_email: str
    customer_token: str
    event_id: str
    event_code: str
    booking_id: str


@pytest.fixture
def world(client: TestClient, db_session: Session) -> World:
    admin = register(client, email="admin@example.com", full_name="Admin")
    promote_to_admin(db_session, admin)
    customer = register(client, email="customer@example.com", full_name="Customer")
    event = create_event(client, bearer(admin["access_token"]), code="CSRF-2027")
    booking = client.post(
        f"/api/events/{event['id']}/book",
        json={"tickets": 2},
        headers=bearer(customer["access_token"]),
    ).json()
    client.cookies.clear()
    return World(
        admin_email="admin@example.com",
        admin_token=admin["access_token"],
        customer_email="customer@example.com",
        customer_token=customer["access_token"],
        event_id=event["id"],
        event_code=event["code"],
        booking_id=booking["id"],
    )


def _browser_as(client: TestClient, email: str) -> str:
    """Sign the client in like a browser (cookies only) and return its CSRF token."""
    client.cookies.clear()
    response = client.post("/api/auth/login", json={"email": email, "password": DEFAULT_PASSWORD})
    assert response.status_code == 200, response.text
    return client.cookies[CSRF_COOKIE]


def _state(db_session: Session) -> tuple[list[Any], list[Any]]:
    """Every event and booking row, to prove a refused request changed nothing."""
    db_session.expire_all()
    events = db_session.execute(text("SELECT * FROM events ORDER BY id")).all()
    bookings = db_session.execute(text("SELECT * FROM bookings ORDER BY id")).all()
    return [tuple(row) for row in events], [tuple(row) for row in bookings]


def _assert_csrf_refused(response: Any) -> None:
    assert response.status_code == 403
    assert response.json()["code"] == "CSRF_FAILED"


# --- Every state-changing endpoint -----------------------------------------------------


@dataclass(frozen=True)
class Write:
    name: str
    method: str
    path: Callable[[World], str]
    body: Callable[[World], dict[str, Any] | None]
    admin: bool  # who may do it
    success: int

    def send(self, client: TestClient, world: World, **headers: str) -> Any:
        return client.request(
            self.method, self.path(world), json=self.body(world), headers=headers or None
        )


def _update_body(world: World) -> dict[str, Any]:
    body = event_payload(code=world.event_code, name="Renamed")
    del body["seats_available"]
    return body


WRITES = [
    Write(
        "create event",
        "POST",
        lambda w: "/api/events",
        lambda w: event_payload(code="CSRF-NEW"),
        admin=True,
        success=201,
    ),
    Write(
        "update event",
        "PUT",
        lambda w: f"/api/events/{w.event_id}",
        _update_body,
        admin=True,
        success=200,
    ),
    Write(
        "delete event",
        "DELETE",
        lambda w: f"/api/events/{w.event_id}",
        lambda w: None,
        admin=True,
        success=204,
    ),
    Write(
        "add seats",
        "POST",
        lambda w: f"/api/events/{w.event_id}/add-seats",
        lambda w: {"seats": 5},
        admin=True,
        success=200,
    ),
    Write(
        "book",
        "POST",
        lambda w: f"/api/events/{w.event_id}/book",
        lambda w: {"tickets": 1},
        admin=False,
        success=201,
    ),
    Write(
        "cancel",
        "POST",
        lambda w: f"/api/bookings/{w.booking_id}/cancel",
        lambda w: None,
        admin=False,
        success=200,
    ),
]
each_write = pytest.mark.parametrize("write", WRITES, ids=[w.name for w in WRITES])


def _actor(world: World, write: Write) -> tuple[str, str]:
    """(email, token) of the user allowed to make this write."""
    if write.admin:
        return world.admin_email, world.admin_token
    return world.customer_email, world.customer_token


def _other(world: World, write: Write) -> tuple[str, str]:
    """(email, token) of a user who may NOT make this write."""
    if write.admin:
        return world.customer_email, world.customer_token
    return world.admin_email, world.admin_token


@each_write
def test_a_cookie_write_without_the_csrf_header_is_refused(
    client: TestClient, db_session: Session, world: World, write: Write
) -> None:
    _browser_as(client, _actor(world, write)[0])
    before = _state(db_session)

    response = write.send(client, world)

    _assert_csrf_refused(response)
    assert _state(db_session) == before


@each_write
def test_a_cookie_write_with_a_wrong_csrf_header_is_refused(
    client: TestClient, db_session: Session, world: World, write: Write
) -> None:
    token = _browser_as(client, _actor(world, write)[0])
    before = _state(db_session)

    response = write.send(client, world, **{CSRF_HEADER: token[::-1]})

    _assert_csrf_refused(response)
    assert _state(db_session) == before


@each_write
def test_a_cookie_write_without_the_csrf_cookie_is_refused(
    client: TestClient, db_session: Session, world: World, write: Write
) -> None:
    # Both halves are required: the header alone is not enough.
    token = _browser_as(client, _actor(world, write)[0])
    client.cookies.delete(CSRF_COOKIE)
    before = _state(db_session)

    response = write.send(client, world, **{CSRF_HEADER: token})

    _assert_csrf_refused(response)
    assert _state(db_session) == before


@each_write
def test_a_forged_but_matching_cookie_and_header_are_refused(
    client: TestClient, db_session: Session, world: World, write: Write
) -> None:
    # Plain double-submit would accept any pair that matches; ours must match the session.
    _browser_as(client, _actor(world, write)[0])
    forged = "A" * 43
    client.cookies.delete(CSRF_COOKIE)
    client.cookies.set(CSRF_COOKIE, forged)
    before = _state(db_session)

    response = write.send(client, world, **{CSRF_HEADER: forged})

    _assert_csrf_refused(response)
    assert _state(db_session) == before


@each_write
def test_a_cookie_write_with_the_sessions_csrf_token_succeeds(
    client: TestClient, world: World, write: Write
) -> None:
    token = _browser_as(client, _actor(world, write)[0])

    response = write.send(client, world, **{CSRF_HEADER: token})

    assert response.status_code == write.success, response.text


@each_write
def test_a_bearer_write_needs_no_csrf_token(client: TestClient, world: World, write: Write) -> None:
    client.cookies.clear()

    response = write.send(client, world, **bearer(_actor(world, write)[1]))

    assert response.status_code == write.success, response.text


@each_write
def test_with_both_credentials_the_bearer_token_decides_and_needs_no_csrf(
    client: TestClient, world: World, write: Write
) -> None:
    # The cookie belongs to a user who may NOT do this; success shows the Bearer token
    # was used, and that the cookie's presence did not bring in a CSRF requirement.
    _browser_as(client, _other(world, write)[0])

    response = write.send(client, world, **bearer(_actor(world, write)[1]))

    assert response.status_code == write.success, response.text


@each_write
def test_an_invalid_bearer_never_falls_back_to_a_cookie_even_with_a_valid_csrf_token(
    client: TestClient, db_session: Session, world: World, write: Write
) -> None:
    token = _browser_as(client, _actor(world, write)[0])
    before = _state(db_session)

    response = write.send(client, world, **{**bearer("not.a.jwt"), CSRF_HEADER: token})

    assert response.status_code == 401
    assert response.json()["code"] == "INVALID_TOKEN"
    assert _state(db_session) == before


# --- Safe methods ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        lambda w: "/api/auth/me",
        lambda w: "/api/events",
        lambda w: f"/api/events/{w.event_id}",
        lambda w: "/api/events/search?q=csrf",
        lambda w: "/api/bookings/me",
        lambda w: f"/api/bookings/{w.booking_id}",
    ],
    ids=["me", "events", "event", "search", "my bookings", "booking"],
)
def test_reads_need_no_csrf_token_even_from_a_foreign_origin(
    client: TestClient, world: World, path: Callable[[World], str]
) -> None:
    _browser_as(client, world.customer_email)

    response = client.get(path(world), headers={"Origin": "https://evil.example"})

    assert response.status_code == 200, response.text


def test_admin_reads_need_no_csrf_token(client: TestClient, world: World) -> None:
    _browser_as(client, world.admin_email)

    assert client.get("/api/admin/summary").status_code == 200
    assert client.get("/api/admin/events").status_code == 200


# --- One session's token never works for another ---------------------------------------

BOOK = WRITES[4]


def test_another_sessions_csrf_token_in_the_header_is_refused(
    client: TestClient, db_session: Session, world: World
) -> None:
    attackers_token = _browser_as(client, world.admin_email)  # the attacker's own session
    _browser_as(client, world.customer_email)  # the victim's browser
    before = _state(db_session)

    response = BOOK.send(client, world, **{CSRF_HEADER: attackers_token})

    _assert_csrf_refused(response)
    assert _state(db_session) == before


def test_another_sessions_csrf_token_in_both_cookie_and_header_is_refused(
    client: TestClient, db_session: Session, world: World
) -> None:
    # The attacker even manages to plant their own CSRF cookie: it is a genuine token,
    # and the pair matches, but it belongs to a different session.
    attackers_token = _browser_as(client, world.admin_email)
    _browser_as(client, world.customer_email)
    client.cookies.delete(CSRF_COOKIE)
    client.cookies.set(CSRF_COOKIE, attackers_token)
    before = _state(db_session)

    response = BOOK.send(client, world, **{CSRF_HEADER: attackers_token})

    _assert_csrf_refused(response)
    assert _state(db_session) == before


def test_csrf_cookie_and_header_without_a_session_are_not_a_credential(
    client: TestClient, world: World
) -> None:
    token = _browser_as(client, world.customer_email)
    client.cookies.delete("__Host-access_token")

    response = BOOK.send(client, world, **{CSRF_HEADER: token})

    assert response.status_code == 401
    assert response.json()["code"] == "NOT_AUTHENTICATED"


def test_an_expired_session_is_401_even_with_its_csrf_token(
    client: TestClient, clock: FixedClock, world: World
) -> None:
    token = _browser_as(client, world.customer_email)
    clock.advance(timedelta(minutes=61))

    response = BOOK.send(client, world, **{CSRF_HEADER: token})

    assert response.status_code == 401
    assert response.json()["code"] == "INVALID_TOKEN"


# --- How the token is compared, and what is logged --------------------------------------


def test_tokens_are_compared_in_constant_time(
    client: TestClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _browser_as(client, world.customer_email)
    compared: list[tuple[Any, Any]] = []
    real = hmac.compare_digest

    def spy(a: Any, b: Any) -> bool:
        compared.append((a, b))
        return real(a, b)

    monkeypatch.setattr(hmac, "compare_digest", spy)

    assert BOOK.send(client, world, **{CSRF_HEADER: token}).status_code == 201
    submitted = {token, token.encode()}
    assert any(a in submitted or b in submitted for a, b in compared)


def test_a_non_ascii_csrf_header_is_refused_not_a_server_error(
    client: TestClient, world: World
) -> None:
    _browser_as(client, world.customer_email)

    # Header values are bytes on the wire; send one that is not ASCII.
    response = client.post(
        f"/api/events/{world.event_id}/book",
        json={"tickets": 1},
        headers={CSRF_HEADER.encode(): "jeton-\xe9".encode("latin-1")},
    )

    _assert_csrf_refused(response)


def test_a_refusal_is_logged_with_its_reason_but_never_the_token(
    client: TestClient, world: World, caplog: pytest.LogCaptureFixture
) -> None:
    token = _browser_as(client, world.customer_email)
    wrong = token[::-1]

    with caplog.at_level(logging.WARNING):
        BOOK.send(client, world, **{CSRF_HEADER: wrong})

    refusals = [r for r in caplog.records if "CSRF" in r.getMessage()]
    assert refusals, "the refusal should be logged"
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert token not in logged and wrong not in logged


# --- Origin check (defence in depth) ----------------------------------------------------


@pytest.mark.parametrize(
    "origin",
    [
        "https://evil.example",
        "https://evil.testserver",  # a sibling subdomain: same site, other origin
        "http://testserver",  # our host, but over plain HTTP
        "https://testserver:8443",  # our host, another port
        "null",  # sandboxed iframes, file: pages, some redirects
    ],
)
def test_a_cookie_write_from_a_foreign_origin_is_refused_even_with_a_valid_token(
    client: TestClient, db_session: Session, world: World, origin: str
) -> None:
    token = _browser_as(client, world.customer_email)
    before = _state(db_session)

    response = BOOK.send(client, world, **{CSRF_HEADER: token, "Origin": origin})

    _assert_csrf_refused(response)
    assert _state(db_session) == before


def test_a_cookie_write_from_our_own_origin_is_accepted(client: TestClient, world: World) -> None:
    token = _browser_as(client, world.customer_email)

    response = BOOK.send(client, world, **{CSRF_HEADER: token, "Origin": OWN_ORIGIN})

    assert response.status_code == 201


def test_the_dev_proxy_origin_is_refused_unless_it_is_trusted(
    client: TestClient, world: World
) -> None:
    token = _browser_as(client, world.customer_email)

    response = BOOK.send(client, world, **{CSRF_HEADER: token, "Origin": DEV_PROXY_ORIGIN})

    _assert_csrf_refused(response)


@pytest.fixture
def trusting_client(
    settings: Settings, clock: FixedClock, world: World, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    """The app configured as for development behind the Vite proxy (from the environment)."""
    monkeypatch.setenv("TRUSTED_ORIGINS", f"{DEV_PROXY_ORIGIN}, https://preview.example.com")
    configured = Settings(environment="test", database_url=settings.database_url, _env_file=None)
    with TestClient(create_app(configured, clock=clock), base_url=OWN_ORIGIN) as trusting:
        yield trusting


@pytest.mark.parametrize("origin", [DEV_PROXY_ORIGIN, "https://preview.example.com"])
def test_trusted_origins_are_accepted(
    trusting_client: TestClient, world: World, origin: str
) -> None:
    token = _browser_as(trusting_client, world.customer_email)

    response = BOOK.send(trusting_client, world, **{CSRF_HEADER: token, "Origin": origin})

    assert response.status_code == 201, response.text


def test_a_trusted_origin_still_needs_the_csrf_token(
    trusting_client: TestClient, world: World
) -> None:
    _browser_as(trusting_client, world.customer_email)

    response = BOOK.send(trusting_client, world, Origin=DEV_PROXY_ORIGIN)

    _assert_csrf_refused(response)


def test_a_bearer_write_from_another_origin_is_not_origin_checked(
    client: TestClient, world: World
) -> None:
    client.cookies.clear()

    response = BOOK.send(
        client, world, **{**bearer(world.customer_token), "Origin": "https://evil.example"}
    )

    assert response.status_code == 201


# --- Plain-HTTP development uses the same rules under the unprefixed names --------------


def test_plain_http_development_enforces_csrf_with_the_unprefixed_cookie(
    plain_http_client: TestClient, world: World
) -> None:
    plain_http_client.cookies.clear()
    login = plain_http_client.post(
        "/api/auth/login", json={"email": world.customer_email, "password": DEFAULT_PASSWORD}
    )
    assert login.status_code == 200
    token = plain_http_client.cookies["csrf_token"]

    refused = BOOK.send(plain_http_client, world)
    accepted = BOOK.send(
        plain_http_client, world, **{CSRF_HEADER: token, "Origin": "http://testserver"}
    )

    _assert_csrf_refused(refused)
    assert accepted.status_code == 201
