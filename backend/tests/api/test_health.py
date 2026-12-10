"""Health endpoints.

Liveness answers "is the process up?" and must not depend on the database, otherwise an
orchestrator would restart healthy API containers during a database outage. Readiness
answers "can this instance serve traffic?" and does check the database.
"""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def client_without_database(settings: Settings) -> Iterator[TestClient]:
    """An app whose database URL points at a port where nothing is listening."""
    unreachable = settings.model_copy(
        update={
            "database_url": "postgresql+psycopg://postgres:postgres@127.0.0.1:1/none",
            "db_connect_timeout_seconds": 1,
        }
    )
    with TestClient(create_app(unreachable), raise_server_exceptions=False) as client:
        yield client


def test_liveness_reports_ok(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_reports_ok_when_database_is_reachable(client: TestClient) -> None:
    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"database": "ok"}}


def test_readiness_reports_unavailable_when_database_is_unreachable(
    client_without_database: TestClient,
) -> None:
    response = client_without_database.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "checks": {"database": "unavailable"}}


def test_liveness_does_not_depend_on_the_database(client_without_database: TestClient) -> None:
    response = client_without_database.get("/health")

    assert response.status_code == 200
