"""Shared pytest fixtures.

Tests always run against a dedicated PostgreSQL test database (see ADR-010), configured by
``TEST_DATABASE_URL``. The default matches ``docker compose up db``.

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

from app.core.config import Settings
from app.main import create_app

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@localhost:5433/event_booking_test",
)
BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def settings() -> Settings:
    return Settings(environment="test", database_url=TEST_DATABASE_URL, _env_file=None)  # type: ignore[call-arg]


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
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def client(app: FastAPI, clean_db: Engine) -> Iterator[TestClient]:
    # raise_server_exceptions=False: assert on the 500 response a real client would see.
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
