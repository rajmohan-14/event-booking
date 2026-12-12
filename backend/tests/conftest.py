"""Shared pytest fixtures.

Tests always run against a dedicated PostgreSQL test database (see ADR-010), configured by
``TEST_DATABASE_URL``. The default matches ``docker compose up db``.

Tests that drive the API run on a fixed clock: "now" is tests.helpers.NOW unless a test
moves it, so time rules (token expiry, "an event that has started cannot be booked") are exact
and never depend on when the suite runs.

The schema is created once per test run by the real Alembic migrations (not
``Base.metadata.create_all``), so every run also proves the migrations work. Tests that
touch the database get clean tables: they are truncated after each test. Truncation rather
than per-test transaction rollback is deliberate: services commit their own transactions,
and the concurrency tests need real commits from many connections.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

from app.core.clock import FixedClock
from app.core.config import Settings
from app.main import create_app
from tests.helpers import NOW, bearer, promote_to_admin, register

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@localhost:5433/event_booking_test",
)
BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def settings() -> Settings:
    return Settings(environment="test", database_url=TEST_DATABASE_URL, _env_file=None)


@pytest.fixture(scope="session")
def db_engine(settings: Settings) -> Iterator[Engine]:
    """An engine for a test database rebuilt from scratch by the migrations."""
    engine = create_engine(settings.database_url)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))

    alembic_config = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_config.attributes["database_url"] = settings.database_url
    alembic_config.attributes["configure_logger"] = False  # keep pytest's log capture
    command.upgrade(alembic_config, "head")

    yield engine
    engine.dispose()


@pytest.fixture
def clean_db(db_engine: Engine) -> Iterator[Engine]:
    """The migrated database; every application table is emptied after the test."""
    yield db_engine
    with db_engine.begin() as connection:
        tables = connection.execute(
            text(
                "SELECT quote_ident(tablename) FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
            )
        ).scalars()
        names = ", ".join(tables)
        if names:
            connection.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))


@pytest.fixture
def db_session(clean_db: Engine) -> Iterator[Session]:
    """A session for arranging data and asserting on it directly in the database."""
    with Session(clean_db) as session:
        yield session


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(NOW)


@pytest.fixture
def app(settings: Settings, clock: FixedClock) -> FastAPI:
    return create_app(settings, clock=clock)


@pytest.fixture
def client(app: FastAPI, clean_db: Engine) -> Iterator[TestClient]:
    # raise_server_exceptions=False: assert on the 500 response a real client would see.
    # HTTPS, as in production: an HTTP client would drop the Secure session cookies.
    with TestClient(
        app, base_url="https://testserver", raise_server_exceptions=False
    ) as test_client:
        yield test_client


@pytest.fixture
def plain_http_client(settings: Settings, clean_db: Engine) -> Iterator[TestClient]:
    """Local development over plain HTTP, with COOKIE_SECURE=false (no __Host- names)."""
    app = create_app(settings.model_copy(update={"cookie_secure": False}))
    with TestClient(app, base_url="http://testserver") as http_client:
        yield http_client


@pytest.fixture
def admin_headers(client: TestClient, db_session: Session) -> dict[str, str]:
    admin = register(client, email="admin@example.com", full_name="Site Admin")
    promote_to_admin(db_session, admin)
    return bearer(admin["access_token"])


@pytest.fixture
def customer_headers(client: TestClient) -> dict[str, str]:
    return bearer(register(client, email="customer@example.com")["access_token"])
