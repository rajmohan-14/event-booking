"""Small helpers shared by API tests."""

import uuid
from datetime import UTC, datetime, timedelta
from http.cookies import Morsel, SimpleCookie
from typing import Any

import httpx2
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models import User

# The fixed "now" of tests that use the `clock` fixture (see tests/conftest.py).
NOW = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)

DEFAULT_PASSWORD = "correct horse battery"


def register(
    client: TestClient,
    email: str = "raj@example.com",
    password: str = DEFAULT_PASSWORD,
    full_name: str = "Raj Mohan",
) -> dict[str, Any]:
    """Register through the API and return the AuthResponse body."""
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "full_name": full_name},
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def promote_to_admin(db_session: Session, registered: dict[str, Any]) -> None:
    db_session.execute(
        update(User).where(User.id == uuid.UUID(registered["user"]["id"])).values(role="admin")
    )
    db_session.commit()


def event_payload(**overrides: Any) -> dict[str, Any]:
    """A valid create-event body: a concert 30 days after the fixed test clock's NOW."""
    return {
        "code": "ROCK-2027",
        "name": "Rock Night",
        "venue": "NSCI Dome, Mumbai",
        "category": "concert",
        "description": "An evening of rock.",
        "starts_at": (NOW + timedelta(days=30)).isoformat(),
        "ticket_price": "1499.00",
        "seats_available": 500,
        **overrides,
    }


def create_event(client: TestClient, headers: dict[str, str], **overrides: Any) -> dict[str, Any]:
    response = client.post("/api/events", json=event_payload(**overrides), headers=headers)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def sign_in(client: TestClient, email: str, password: str = DEFAULT_PASSWORD) -> dict[str, str]:
    """Log in through the API and return bearer headers.

    Needed after moving a test clock forward by more than a token's 60-minute lifetime.
    """
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return bearer(response.json()["access_token"])


def set_cookies(response: httpx2.Response) -> dict[str, Morsel[str]]:
    """The cookies a response sets, by name, with their attributes (HttpOnly, Max-Age...)."""
    jar: SimpleCookie = SimpleCookie()
    for header in response.headers.get_list("set-cookie"):
        jar.load(header)
    return dict(jar)
