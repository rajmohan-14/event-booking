"""How the app knows its own public origin, and whose forwarded headers it believes (ADR-023).

The Origin checks (sign-in, and CSRF on cookie writes) compare the browser's Origin with
"our own origin". Behind a reverse proxy the request reaches the app as, say,
http://app-internal:8000, not the public https://lumen.example.com, so:

- PUBLIC_ORIGIN, when set (required in production), IS our own origin. Nothing in the
  request - Host, X-Forwarded-*, the internal address - can change it.
- Without it (development, tests) the origin comes from the request: scheme and Host.
- X-Forwarded-Proto and X-Forwarded-For are honoured only from TRUSTED_PROXIES (IP
  addresses or networks); from anyone else they are ignored.
"""

import importlib
import importlib.util
from collections.abc import Callable, Iterator
from contextlib import ExitStack

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.clock import FixedClock
from app.core.config import Settings
from app.main import create_app
from tests.helpers import DEFAULT_PASSWORD, bearer, create_event, promote_to_admin, set_cookies

PUBLIC = "https://lumen.example.com"
INTERNAL = "http://app-internal:8000"
LOGIN = "/api/auth/login"

MakeClient = Callable[..., TestClient]


@pytest.fixture
def make_client(
    settings: Settings, clock: FixedClock, clean_db: object, monkeypatch: pytest.MonkeyPatch
) -> Iterator[MakeClient]:
    """Build the app from environment variables, reached at `base_url` from `peer`."""
    with ExitStack() as stack:

        def make(*, env: dict[str, str], base_url: str, peer: str = "testclient") -> TestClient:
            for name, value in env.items():
                monkeypatch.setenv(name, value)
            configured = Settings(
                environment="test", database_url=settings.database_url, _env_file=None
            )
            app = create_app(configured, clock=clock)
            client = TestClient(app, base_url=base_url, client=(peer, 50000))
            return stack.enter_context(client)

        yield make


def _register(client: TestClient, email: str = "raj@example.com") -> dict[str, str]:
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": DEFAULT_PASSWORD, "full_name": "Raj"},
    )
    assert response.status_code == 201, response.text
    body: dict[str, str] = response.json()
    return body


def _login(client: TestClient, **headers: str) -> int:
    response = client.post(
        LOGIN, json={"email": "raj@example.com", "password": DEFAULT_PASSWORD}, headers=headers
    )
    return response.status_code


# --- PUBLIC_ORIGIN ---------------------------------------------------------------------


def test_with_a_public_origin_sign_in_accepts_it_even_via_an_internal_address(
    make_client: MakeClient,
) -> None:
    app = make_client(env={"PUBLIC_ORIGIN": PUBLIC}, base_url=INTERNAL)
    _register(app)

    assert _login(app, Origin=PUBLIC) == 200


def test_with_a_public_origin_the_internal_address_is_not_our_origin(
    make_client: MakeClient,
) -> None:
    app = make_client(env={"PUBLIC_ORIGIN": PUBLIC}, base_url=INTERNAL)
    _register(app)

    assert _login(app, Origin=INTERNAL) == 403


def test_a_trailing_slash_in_the_public_origin_is_ignored(make_client: MakeClient) -> None:
    app = make_client(env={"PUBLIC_ORIGIN": PUBLIC + "/"}, base_url=INTERNAL)
    _register(app)

    assert _login(app, Origin=PUBLIC) == 200


def test_a_spoofed_host_header_cannot_make_a_foreign_origin_ours(
    make_client: MakeClient,
) -> None:
    app = make_client(env={"PUBLIC_ORIGIN": PUBLIC}, base_url="https://testserver")
    _register(app)

    assert _login(app, Host="evil.example", Origin="https://evil.example") == 403


def test_with_a_public_origin_cookie_writes_are_checked_against_it(
    make_client: MakeClient, db_session: Session
) -> None:
    app = make_client(env={"PUBLIC_ORIGIN": PUBLIC}, base_url=INTERNAL)
    admin = _register(app, "admin@example.com")
    promote_to_admin(db_session, admin)
    event = create_event(app, bearer(admin["access_token"]))
    # The browser talks HTTPS to the proxy, so it keeps the Secure cookies; the test client
    # talks plain HTTP to the app, so the cookies are passed along by hand, as a proxy would.
    login = app.post(LOGIN, json={"email": "admin@example.com", "password": DEFAULT_PASSWORD})
    cookies = set_cookies(login)
    session = cookies["__Host-access_token"].value
    csrf = cookies["__Host-csrf_token"].value
    browser = {
        "Cookie": f"__Host-access_token={session}; __Host-csrf_token={csrf}",
        "X-CSRF-Token": csrf,
    }
    app.cookies.clear()

    from_public = app.post(
        f"/api/events/{event['id']}/add-seats",
        json={"seats": 1},
        headers={**browser, "Origin": PUBLIC},
    )
    from_internal = app.post(
        f"/api/events/{event['id']}/add-seats",
        json={"seats": 1},
        headers={**browser, "Origin": INTERNAL},
    )

    assert from_public.status_code == 200, from_public.text
    assert from_internal.status_code == 403
    assert from_internal.json()["code"] == "CSRF_FAILED"


# --- Forwarded headers: only from TRUSTED_PROXIES ---------------------------------------


def test_forwarded_headers_are_ignored_by_default(make_client: MakeClient) -> None:
    # Anyone can send X-Forwarded-Proto; without configured proxies it changes nothing.
    app = make_client(env={}, base_url="http://testserver", peer="10.1.2.3")
    _register(app)

    status = _login(app, **{"X-Forwarded-Proto": "https", "Origin": "https://testserver"})

    assert status == 403


def test_forwarded_headers_from_a_trusted_proxy_are_honoured(make_client: MakeClient) -> None:
    # The proxy terminated TLS and says so: the public request was HTTPS.
    app = make_client(
        env={"TRUSTED_PROXIES": "10.0.0.0/8"}, base_url="http://testserver", peer="10.1.2.3"
    )
    _register(app)

    status = _login(app, **{"X-Forwarded-Proto": "https", "Origin": "https://testserver"})

    assert status == 200


def test_forwarded_headers_from_an_untrusted_peer_are_ignored(make_client: MakeClient) -> None:
    app = make_client(
        env={"TRUSTED_PROXIES": "10.0.0.0/8"}, base_url="http://testserver", peer="203.0.113.9"
    )
    _register(app)

    status = _login(app, **{"X-Forwarded-Proto": "https", "Origin": "https://testserver"})

    assert status == 403


# --- The supported way to run the server -----------------------------------------------


def test_the_server_entry_point_leaves_forwarded_headers_to_the_app(settings: Settings) -> None:
    # `uvicorn app.main:app` would trust X-Forwarded-* from 127.0.0.1 by itself, whatever
    # TRUSTED_PROXIES says. `python -m app.serve` turns that off, so TRUSTED_PROXIES is
    # the only place where forwarded headers are trusted.
    assert importlib.util.find_spec("app.serve") is not None, "python -m app.serve is missing"
    serve = importlib.import_module("app.serve")

    config = serve.server_config(host="0.0.0.0", port=8000)

    assert config.proxy_headers is False
    assert config.factory is True
    assert config.app == "app.main:create_app"
