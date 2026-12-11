"""POST /api/events/{id}/add-seats (admin only; ADR-015)."""

import uuid
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.clock import FixedClock
from tests.helpers import create_event, sign_in


@pytest.fixture
def event(client: TestClient, admin_headers: dict[str, str]) -> dict[str, Any]:
    return create_event(client, admin_headers, seats_available=500)


def _add(client: TestClient, headers: dict[str, str], event_id: str, body: Any) -> Any:
    return client.post(f"/api/events/{event_id}/add-seats", json=body, headers=headers)


def test_admin_adds_seats(
    client: TestClient, admin_headers: dict[str, str], event: dict[str, Any]
) -> None:
    response = _add(client, admin_headers, event["id"], {"seats": 50})

    assert response.status_code == 200
    assert response.json()["total_seats"] == 550
    assert response.json()["seats_available"] == 550


def test_added_seats_accumulate(
    client: TestClient, admin_headers: dict[str, str], event: dict[str, Any]
) -> None:
    _add(client, admin_headers, event["id"], {"seats": 50})
    response = _add(client, admin_headers, event["id"], {"seats": 25})

    assert response.json()["total_seats"] == 575


@pytest.mark.parametrize(
    "body",
    [
        {"seats": 0},
        {"seats": -5},
        {"seats": 2.5},
        {"seats": "10"},
        {"seats": True},
        {"seats": 100_001},
        {},
        {"seats": 10, "price": "0"},
    ],
)
def test_invalid_seat_count_is_rejected_and_nothing_changes(
    client: TestClient, admin_headers: dict[str, str], event: dict[str, Any], body: Any
) -> None:
    response = _add(client, admin_headers, event["id"], body)

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    unchanged = client.get(f"/api/events/{event['id']}", headers=admin_headers).json()
    assert unchanged["total_seats"] == unchanged["seats_available"] == 500


def test_seats_cannot_be_added_once_the_event_has_started(
    client: TestClient, admin_headers: dict[str, str], event: dict[str, Any], clock: FixedClock
) -> None:
    clock.advance(timedelta(days=31))
    fresh_admin = sign_in(client, "admin@example.com")

    response = _add(client, fresh_admin, event["id"], {"seats": 50})

    assert response.status_code == 409
    assert response.json()["code"] == "EVENT_ALREADY_STARTED"


def test_seats_cannot_be_added_to_a_deleted_event(
    client: TestClient, admin_headers: dict[str, str], event: dict[str, Any]
) -> None:
    client.delete(f"/api/events/{event['id']}", headers=admin_headers)

    response = _add(client, admin_headers, event["id"], {"seats": 50})

    assert response.status_code == 404
    assert response.json()["code"] == "EVENT_NOT_FOUND"


def test_unknown_event_is_not_found(client: TestClient, admin_headers: dict[str, str]) -> None:
    assert _add(client, admin_headers, str(uuid.uuid4()), {"seats": 5}).status_code == 404


def test_customers_cannot_add_seats(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any]
) -> None:
    assert _add(client, customer_headers, event["id"], {"seats": 50}).status_code == 403
