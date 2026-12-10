"""Shared pytest fixtures.

Tests always run against a dedicated PostgreSQL test database (see ADR-010), configured by
``TEST_DATABASE_URL``. The default matches ``docker compose up db``.
"""

import os
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@localhost:5433/event_booking_test",
)


@pytest.fixture(scope="session")
def settings() -> Settings:
    return Settings(environment="test", database_url=TEST_DATABASE_URL, _env_file=None)  # type: ignore[call-arg]


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    # raise_server_exceptions=False: assert on the 500 response a real client would see.
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
