"""The API's error contract (RFC 9457 Problem Details, see docs/api-contract.md).

Every failure, whatever raised it, must reach the client in the same shape, with a stable
machine-readable ``code`` and a ``request_id`` that matches the response header and logs.
"""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.config import Settings
from app.core.errors import ConflictError
from app.main import create_app

PROBLEM_JSON = "application/problem+json"


class _Payload(BaseModel):
    quantity: int
    password: str


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    """An app with a few test-only routes that fail in different ways."""
    app: FastAPI = create_app(settings)

    @app.get("/_test/conflict")
    def conflict() -> None:
        raise ConflictError("Only 3 seats are available.", code="INSUFFICIENT_SEATS")

    @app.get("/_test/crash")
    def crash() -> None:
        raise RuntimeError("database password is hunter2")

    @app.post("/_test/validate")
    def validate(payload: _Payload) -> _Payload:
        return payload

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def test_domain_error_is_rendered_as_problem_details(client: TestClient) -> None:
    response = client.get("/_test/conflict")

    assert response.status_code == 409
    assert response.headers["content-type"] == PROBLEM_JSON
    body = response.json()
    assert body["type"] == "about:blank"
    assert body["title"] == "Conflict"
    assert body["status"] == 409
    assert body["detail"] == "Only 3 seats are available."
    assert body["code"] == "INSUFFICIENT_SEATS"
    assert body["request_id"] == response.headers["x-request-id"]


def test_unknown_route_returns_problem_details(client: TestClient) -> None:
    response = client.get("/api/does-not-exist")

    assert response.status_code == 404
    assert response.headers["content-type"] == PROBLEM_JSON
    assert response.json()["code"] == "NOT_FOUND"


def test_wrong_method_returns_problem_details(client: TestClient) -> None:
    response = client.delete("/health")

    assert response.status_code == 405
    assert response.json()["code"] == "METHOD_NOT_ALLOWED"


def test_validation_error_lists_each_invalid_field(client: TestClient) -> None:
    response = client.post("/_test/validate", json={"quantity": "lots", "password": "x"})

    assert response.status_code == 422
    assert response.headers["content-type"] == PROBLEM_JSON
    body = response.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert [error["loc"] for error in body["errors"]] == [["body", "quantity"]]


def test_validation_error_never_echoes_submitted_values(client: TestClient) -> None:
    # FastAPI's default 422 body includes the submitted input, which can contain passwords.
    response = client.post("/_test/validate", json={"quantity": "lots", "password": "hunter2"})

    assert response.status_code == 422
    assert "hunter2" not in response.text


def test_malformed_json_is_a_validation_error(client: TestClient) -> None:
    response = client.post(
        "/_test/validate", content=b"{not json", headers={"content-type": "application/json"}
    )

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_unexpected_error_returns_generic_500_without_internals(client: TestClient) -> None:
    response = client.get("/_test/crash")

    assert response.status_code == 500
    assert response.headers["content-type"] == PROBLEM_JSON
    body = response.json()
    assert body["code"] == "INTERNAL_ERROR"
    assert "hunter2" not in response.text
    assert "RuntimeError" not in response.text
    assert body["request_id"] == response.headers["x-request-id"]


def test_every_response_carries_a_request_id(client: TestClient) -> None:
    first = client.get("/health")
    second = client.get("/health")

    assert first.headers["x-request-id"]
    assert first.headers["x-request-id"] != second.headers["x-request-id"]


def test_client_supplied_request_id_is_propagated(client: TestClient) -> None:
    response = client.get("/_test/conflict", headers={"X-Request-ID": "trace-abc-123"})

    assert response.headers["x-request-id"] == "trace-abc-123"
    assert response.json()["request_id"] == "trace-abc-123"


@pytest.mark.parametrize("unsafe_id", ["x" * 200, "has spaces", "line\tbreak"])
def test_unsafe_client_request_id_is_replaced(client: TestClient, unsafe_id: str) -> None:
    # Request ids end up in logs; arbitrary client input must not be written there verbatim.
    response = client.get("/health", headers={"X-Request-ID": unsafe_id})

    assert response.headers["x-request-id"] != unsafe_id
