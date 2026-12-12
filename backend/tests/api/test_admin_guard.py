"""The admin-only guard used by event management endpoints (403 ADMIN_REQUIRED)."""

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, update
from sqlalchemy.orm import Session

from app.api.deps import AdminUser
from app.core.config import Settings
from app.main import create_app
from app.models import User
from tests.helpers import bearer, register

ADMIN_ONLY = "/_test/admin-only"


@pytest.fixture
def guarded_client(settings: Settings, clean_db: Engine) -> Iterator[TestClient]:
    """An app with one test-only route protected by the admin guard."""
    app = create_app(settings)

    @app.get(ADMIN_ONLY)
    def admin_only(admin: AdminUser) -> dict[str, str]:
        return {"admin": admin.email}

    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


def _make_admin(db_session: Session, registered: dict[str, Any]) -> None:
    db_session.execute(
        update(User).where(User.id == uuid.UUID(registered["user"]["id"])).values(role="admin")
    )
    db_session.commit()


def test_anonymous_request_is_not_authenticated(guarded_client: TestClient) -> None:
    guarded_client.cookies.clear()  # anonymous: no Authorization header and no session cookie
    response = guarded_client.get(ADMIN_ONLY)

    assert response.status_code == 401
    assert response.json()["code"] == "NOT_AUTHENTICATED"


def test_customer_is_forbidden(guarded_client: TestClient) -> None:
    customer = register(guarded_client)

    response = guarded_client.get(ADMIN_ONLY, headers=bearer(customer["access_token"]))

    assert response.status_code == 403
    assert response.json()["code"] == "ADMIN_REQUIRED"


def test_admin_is_allowed(guarded_client: TestClient, db_session: Session) -> None:
    registered = register(guarded_client, email="admin@example.com")
    _make_admin(db_session, registered)

    response = guarded_client.get(ADMIN_ONLY, headers=bearer(registered["access_token"]))

    assert response.status_code == 200
    assert response.json() == {"admin": "admin@example.com"}
