"""GET /api/bookings/{id}: one booking, for its owner only (the digital ticket page).

Visibility follows the cancellation rule (ADR-022): only the person who made the booking
sees it. Admins get 403 too; their view of sales is the aggregate admin endpoints, not
individual customers' tickets (least privilege).
"""

import uuid
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.clock import FixedClock
from tests.helpers import bearer, create_event, register, sign_in


@pytest.fixture
def event(client: TestClient, admin_headers: dict[str, str]) -> dict[str, Any]:
    return create_event(client, admin_headers, seats_available=10)


@pytest.fixture
def booking(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any]
) -> dict[str, Any]:
    response = client.post(
        f"/api/events/{event['id']}/book", json={"tickets": 2}, headers=customer_headers
    )
    assert response.status_code == 201
    body: dict[str, Any] = response.json()
    return body


def _get(client: TestClient, headers: dict[str, str], booking_id: str) -> Any:
    return client.get(f"/api/bookings/{booking_id}", headers=headers)


def test_the_owner_sees_their_booking(
    client: TestClient, customer_headers: dict[str, str], booking: dict[str, Any]
) -> None:
    response = _get(client, customer_headers, booking["id"])

    assert response.status_code == 200
    assert response.json() == booking


def test_a_cancellation_shows_on_the_booking(
    client: TestClient, customer_headers: dict[str, str], booking: dict[str, Any]
) -> None:
    cancelled = client.post(f"/api/bookings/{booking['id']}/cancel", headers=customer_headers)

    assert _get(client, customer_headers, booking["id"]).json() == cancelled.json()


def test_can_cancel_turns_false_once_the_event_starts(
    client: TestClient, booking: dict[str, Any], clock: FixedClock
) -> None:
    clock.advance(timedelta(days=31))
    owner = sign_in(client, "customer@example.com")

    assert _get(client, owner, booking["id"]).json()["can_cancel"] is False


def test_a_booking_for_a_deleted_event_is_still_shown(
    client: TestClient,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
    booking: dict[str, Any],
) -> None:
    client.delete(f"/api/events/{booking['event']['id']}", headers=admin_headers)

    assert _get(client, customer_headers, booking["id"]).status_code == 200


def test_another_customer_cannot_see_it(client: TestClient, booking: dict[str, Any]) -> None:
    stranger = bearer(register(client, email="stranger@example.com")["access_token"])

    response = _get(client, stranger, booking["id"])

    assert response.status_code == 403
    assert response.json()["code"] == "NOT_BOOKING_OWNER"
    assert booking["id"] not in response.text


def test_an_admin_cannot_see_someone_elses_booking(
    client: TestClient, admin_headers: dict[str, str], booking: dict[str, Any]
) -> None:
    response = _get(client, admin_headers, booking["id"])

    assert response.status_code == 403
    assert response.json()["code"] == "NOT_BOOKING_OWNER"


def test_unknown_booking_is_not_found(client: TestClient, customer_headers: dict[str, str]) -> None:
    response = _get(client, customer_headers, str(uuid.uuid4()))

    assert response.status_code == 404
    assert response.json()["code"] == "BOOKING_NOT_FOUND"


def test_malformed_id_is_a_validation_error(
    client: TestClient, customer_headers: dict[str, str]
) -> None:
    assert _get(client, customer_headers, "not-a-uuid").status_code == 422


def test_me_is_still_the_bookings_list(
    client: TestClient, customer_headers: dict[str, str], booking: dict[str, Any]
) -> None:
    # /api/bookings/me must not be captured by /api/bookings/{booking_id}.
    response = client.get("/api/bookings/me", headers=customer_headers)

    assert response.status_code == 200
    assert response.json()["items"] == [booking]


def test_requires_sign_in(client: TestClient, booking: dict[str, Any]) -> None:
    client.cookies.clear()  # anonymous: no Authorization header and no session cookie
    assert client.get(f"/api/bookings/{booking['id']}").status_code == 401
