"""Origin check on sign-in and registration (ADR-023): no login CSRF from other sites.

These endpoints have no session yet, so there is no CSRF token to check. The risk is login
CSRF: a foreign page posts the attacker's credentials and the victim's browser is signed in
to the attacker's account (and, say, books under it). Browsers always send an Origin header
with a POST, so:

- an Origin that is not our own (or in TRUSTED_ORIGINS) is refused with 403 CSRF_FAILED,
  before the credentials are looked at, and no cookies are set;
- no Origin header means a non-browser client (curl, a mobile app, a server): allowed, so
  API clients keep working.

Two other layers already stop a cross-site login today and are pinned here too: the body
must be JSON (a plain HTML form cannot send it), and a cross-origin JSON POST needs a CORS
preflight that this app does not grant. The Origin check keeps login safe if either changes.
"""

from collections.abc import Iterator

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.clock import FixedClock
from app.core.config import Settings
from app.main import create_app
from app.models import User
from tests.helpers import DEFAULT_PASSWORD, register, set_cookies

LOGIN = "/api/auth/login"
REGISTER = "/api/auth/register"
OWN_ORIGIN = "https://testserver"
DEV_PROXY_ORIGIN = "http://localhost:5173"
FOREIGN_ORIGINS = [
    "https://evil.example",
    "https://evil.testserver",  # a sibling subdomain
    "http://testserver",  # our host over plain HTTP
    "https://testserver:8443",  # our host, another port
    "null",
]


def _login_body(password: str = DEFAULT_PASSWORD) -> dict[str, str]:
    return {"email": "raj@example.com", "password": password}


def _register_body(email: str = "new@example.com") -> dict[str, str]:
    return {"email": email, "password": DEFAULT_PASSWORD, "full_name": "New"}


def _users_named(db_session: Session, email: str) -> int:
    db_session.expire_all()
    count: int = db_session.execute(
        select(func.count()).select_from(User).where(User.email == email)
    ).scalar_one()
    return count


def _assert_refused(response: httpx2.Response) -> None:
    assert response.status_code == 403
    assert response.json()["code"] == "CSRF_FAILED"
    assert set_cookies(response) == {}


@pytest.mark.parametrize("origin", FOREIGN_ORIGINS)
def test_login_from_a_foreign_origin_is_refused_and_sets_no_cookies(
    client: TestClient, origin: str
) -> None:
    register(client)
    client.cookies.clear()

    _assert_refused(client.post(LOGIN, json=_login_body(), headers={"Origin": origin}))


@pytest.mark.parametrize("origin", FOREIGN_ORIGINS)
def test_registration_from_a_foreign_origin_is_refused_and_creates_nothing(
    client: TestClient, db_session: Session, origin: str
) -> None:
    response = client.post(REGISTER, json=_register_body(), headers={"Origin": origin})

    _assert_refused(response)
    assert _users_named(db_session, "new@example.com") == 0


def test_a_foreign_login_is_refused_before_the_password_is_checked(client: TestClient) -> None:
    # Same answer for right and wrong passwords: a foreign page learns nothing from it.
    register(client)
    client.cookies.clear()
    foreign = {"Origin": "https://evil.example"}

    right = client.post(LOGIN, json=_login_body(), headers=foreign)
    wrong = client.post(LOGIN, json=_login_body("wrong password"), headers=foreign)

    assert right.status_code == wrong.status_code == 403
    assert right.json()["code"] == wrong.json()["code"] == "CSRF_FAILED"


def test_api_clients_without_an_origin_can_still_sign_in_and_register(
    client: TestClient,
) -> None:
    registered = client.post(REGISTER, json=_register_body("api@example.com"))
    logged_in = client.post(LOGIN, json={"email": "api@example.com", "password": DEFAULT_PASSWORD})

    assert registered.status_code == 201
    assert logged_in.status_code == 200


def test_our_own_pages_can_sign_in_and_register(client: TestClient) -> None:
    own = {"Origin": OWN_ORIGIN}

    registered = client.post(REGISTER, json=_register_body("own@example.com"), headers=own)
    logged_in = client.post(
        LOGIN, json={"email": "own@example.com", "password": DEFAULT_PASSWORD}, headers=own
    )

    assert registered.status_code == 201
    assert logged_in.status_code == 200


def test_the_dev_proxy_origin_is_refused_unless_trusted(client: TestClient) -> None:
    response = client.post(REGISTER, json=_register_body(), headers={"Origin": DEV_PROXY_ORIGIN})

    _assert_refused(response)


@pytest.fixture
def trusting_client(
    settings: Settings, clock: FixedClock, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    monkeypatch.setenv("TRUSTED_ORIGINS", DEV_PROXY_ORIGIN)
    configured = Settings(environment="test", database_url=settings.database_url, _env_file=None)
    with TestClient(create_app(configured, clock=clock), base_url=OWN_ORIGIN) as trusting:
        yield trusting


def test_a_trusted_origin_can_sign_in_and_register(trusting_client: TestClient) -> None:
    proxy = {"Origin": DEV_PROXY_ORIGIN}

    registered = trusting_client.post(
        REGISTER, json=_register_body("dev@example.com"), headers=proxy
    )
    logged_in = trusting_client.post(
        LOGIN, json={"email": "dev@example.com", "password": DEFAULT_PASSWORD}, headers=proxy
    )

    assert registered.status_code == 201
    assert logged_in.status_code == 200


@pytest.mark.parametrize("content_type", ["text/plain", "application/x-www-form-urlencoded"])
def test_a_body_a_plain_html_form_could_send_is_not_a_login(
    client: TestClient, content_type: str
) -> None:
    # Pins the existing JSON-only behaviour, one of the layers in front of login CSRF.
    register(client)
    client.cookies.clear()

    response = client.post(
        LOGIN,
        content=f'{{"email": "raj@example.com", "password": "{DEFAULT_PASSWORD}"}}',
        headers={"Content-Type": content_type},
    )

    assert response.status_code == 422
    assert set_cookies(response) == {}
