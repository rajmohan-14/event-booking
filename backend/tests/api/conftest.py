"""Fixtures for API tests.

API tests run on a fixed clock: "now" is NOW unless a test moves it. Time rules (token
expiry, "an event that has started cannot be booked") are then exact and never depend on
when the suite happens to run.
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.clock import FixedClock
from app.core.config import Settings
from app.main import create_app
from tests.helpers import NOW, bearer, promote_to_admin, register


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(NOW)


@pytest.fixture
def app(settings: Settings, clock: FixedClock) -> FastAPI:
    return create_app(settings, clock=clock)


@pytest.fixture
def admin_headers(client: TestClient, db_session: Session) -> dict[str, str]:
    admin = register(client, email="admin@example.com", full_name="Site Admin")
    promote_to_admin(db_session, admin)
    return bearer(admin["access_token"])


@pytest.fixture
def customer_headers(client: TestClient) -> dict[str, str]:
    return bearer(register(client, email="customer@example.com")["access_token"])
