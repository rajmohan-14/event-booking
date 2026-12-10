"""GET /api/auth/me and the bearer-token checks every protected endpoint relies on."""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, update
from sqlalchemy.orm import Session

from app.core.clock import FixedClock
from app.core.config import Settings
from app.main import create_app
from app.models import User
from tests.helpers import bearer, register

ME = "/api/auth/me"
START = datetime(2027, 1, 15, 12, 0, tzinfo=UTC)


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(START)


@pytest.fixture
def timed_client(settings: Settings, clean_db: Engine, clock: FixedClock) -> Iterator[TestClient]:
    """A client for an app whose clock only moves when the test moves it."""
    with TestClient(create_app(settings, clock=clock), raise_server_exceptions=False) as client:
        yield client


def test_returns_the_signed_in_users_profile(client: TestClient) -> None:
    registered = register(client)

    response = client.get(ME, headers=bearer(registered["access_token"]))

    assert response.status_code == 200
    assert response.json() == registered["user"]


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Basic cmFqOnNlY3JldA=="}, {"Authorization": "Bearer "}],
    ids=["no header", "basic scheme", "empty bearer"],
)
def test_missing_credentials_are_not_authenticated(
    client: TestClient, headers: dict[str, str]
) -> None:
    response = client.get(ME, headers=headers)

    assert response.status_code == 401
    assert response.json()["code"] == "NOT_AUTHENTICATED"
    assert response.headers["www-authenticate"] == "Bearer"


def test_garbage_token_is_invalid(client: TestClient) -> None:
    response = client.get(ME, headers=bearer("not.a.jwt"))

    assert response.status_code == 401
    assert response.json()["code"] == "INVALID_TOKEN"
    assert response.headers["www-authenticate"] == "Bearer"


def test_token_signed_with_another_secret_is_invalid(client: TestClient) -> None:
    user_id = register(client)["user"]["id"]
    forged = jwt.encode(
        {"sub": user_id, "iat": 1, "exp": 9999999999},
        "an-attackers-secret-that-is-32-characters!",
        algorithm="HS256",
    )

    response = client.get(ME, headers=bearer(forged))

    assert response.status_code == 401
    assert response.json()["code"] == "INVALID_TOKEN"


def test_token_is_valid_until_sixty_minutes(timed_client: TestClient, clock: FixedClock) -> None:
    token = register(timed_client)["access_token"]

    clock.advance(timedelta(minutes=59))
    still_valid = timed_client.get(ME, headers=bearer(token))
    clock.advance(timedelta(minutes=2))
    expired = timed_client.get(ME, headers=bearer(token))

    assert still_valid.status_code == 200
    assert expired.status_code == 401
    assert expired.json()["code"] == "INVALID_TOKEN"


def test_token_of_a_deleted_user_stops_working(client: TestClient, db_session: Session) -> None:
    registered = register(client)
    db_session.execute(delete(User).where(User.id == uuid.UUID(registered["user"]["id"])))
    db_session.commit()

    response = client.get(ME, headers=bearer(registered["access_token"]))

    assert response.status_code == 401
    assert response.json()["code"] == "INVALID_TOKEN"


def test_role_comes_from_the_database_not_the_token(
    client: TestClient, db_session: Session
) -> None:
    # Promotion (or demotion) takes effect at once, without waiting for the token to expire.
    registered = register(client)
    db_session.execute(
        update(User).where(User.id == uuid.UUID(registered["user"]["id"])).values(role="admin")
    )
    db_session.commit()

    response = client.get(ME, headers=bearer(registered["access_token"]))

    assert response.json()["role"] == "admin"
