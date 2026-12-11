"""POST /api/bookings/{id}/cancel (ADR-006, ADR-022)."""

import uuid
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.clock import FixedClock
from tests.helpers import NOW, bearer, create_event, register, sign_in


@pytest.fixture
def event(client: TestClient, admin_headers: dict[str, str]) -> dict[str, Any]:
    return create_event(client, admin_headers, seats_available=10)


@pytest.fixture
def booking(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any]
) -> dict[str, Any]:
    response = client.post(
        f"/api/events/{event['id']}/book", json={"tickets": 3}, headers=customer_headers
    )
    assert response.status_code == 201
    body: dict[str, Any] = response.json()
    return body


def _cancel(client: TestClient, headers: dict[str, str], booking_id: str) -> Any:
    return client.post(f"/api/bookings/{booking_id}/cancel", headers=headers)


def _seats(client: TestClient, headers: dict[str, str], event_id: str) -> tuple[int, int]:
    event = client.get(f"/api/events/{event_id}", headers=headers).json()
    return event["seats_available"], event["total_seats"]


def test_owner_cancels_a_booking(
    client: TestClient,
    customer_headers: dict[str, str],
    booking: dict[str, Any],
    clock: FixedClock,
) -> None:
    clock.advance(timedelta(minutes=10))

    response = _cancel(client, customer_headers, booking["id"])

    assert response.status_code == 200
    cancelled = response.json()
    assert cancelled["id"] == booking["id"]
    assert cancelled["status"] == "cancelled"
    assert cancelled["cancelled_at"] == (NOW + timedelta(minutes=10)).isoformat().replace(
        "+00:00", "Z"
    )
    assert cancelled["can_cancel"] is False
    assert cancelled["total_price"] == booking["total_price"]  # the record is kept as it was


def test_cancelling_returns_the_seats(
    client: TestClient,
    customer_headers: dict[str, str],
    event: dict[str, Any],
    booking: dict[str, Any],
) -> None:
    assert _seats(client, customer_headers, event["id"]) == (7, 10)

    _cancel(client, customer_headers, booking["id"])

    assert _seats(client, customer_headers, event["id"]) == (10, 10)


def test_a_booking_cannot_be_cancelled_twice(
    client: TestClient,
    customer_headers: dict[str, str],
    event: dict[str, Any],
    booking: dict[str, Any],
) -> None:
    _cancel(client, customer_headers, booking["id"])

    again = _cancel(client, customer_headers, booking["id"])

    assert again.status_code == 409
    assert again.json()["code"] == "BOOKING_ALREADY_CANCELLED"
    assert _seats(client, customer_headers, event["id"]) == (10, 10)  # returned once only


def test_the_cancellation_shows_in_my_bookings(
    client: TestClient, customer_headers: dict[str, str], booking: dict[str, Any]
) -> None:
    cancelled = _cancel(client, customer_headers, booking["id"]).json()

    assert client.get("/api/bookings/me", headers=customer_headers).json()["items"] == [cancelled]


def test_another_user_cannot_cancel_it(
    client: TestClient,
    customer_headers: dict[str, str],
    event: dict[str, Any],
    booking: dict[str, Any],
) -> None:
    stranger = bearer(register(client, email="stranger@example.com")["access_token"])

    response = _cancel(client, stranger, booking["id"])

    assert response.status_code == 403
    assert response.json()["code"] == "NOT_BOOKING_OWNER"
    assert _seats(client, customer_headers, event["id"]) == (7, 10)


def test_an_admin_cannot_cancel_someone_elses_booking(
    client: TestClient, admin_headers: dict[str, str], booking: dict[str, Any]
) -> None:
    # The spec: "only the user who made it". Being an admin does not change that.
    response = _cancel(client, admin_headers, booking["id"])

    assert response.status_code == 403
    assert response.json()["code"] == "NOT_BOOKING_OWNER"


def test_a_stranger_learns_nothing_about_the_bookings_state(
    client: TestClient, customer_headers: dict[str, str], booking: dict[str, Any]
) -> None:
    # Ownership is checked first: no "already cancelled" for someone else's booking.
    _cancel(client, customer_headers, booking["id"])
    stranger = bearer(register(client, email="stranger@example.com")["access_token"])

    assert _cancel(client, stranger, booking["id"]).json()["code"] == "NOT_BOOKING_OWNER"


@pytest.mark.parametrize(
    "delta", [timedelta(0), timedelta(hours=2)], ids=["exactly at the start", "after"]
)
def test_cannot_cancel_once_the_event_has_started(
    client: TestClient,
    event: dict[str, Any],
    booking: dict[str, Any],
    clock: FixedClock,
    delta: timedelta,
) -> None:
    clock.advance(timedelta(days=30) + delta)  # the event starts NOW + 30 days
    owner = sign_in(client, "customer@example.com")

    response = _cancel(client, owner, booking["id"])

    assert response.status_code == 409
    assert response.json()["code"] == "EVENT_ALREADY_STARTED"
    assert _seats(client, owner, event["id"])[0] == 7


def test_a_booking_for_a_deleted_event_can_still_be_cancelled(
    client: TestClient,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
    booking: dict[str, Any],
) -> None:
    # ADR-022: bookings stay valid, and cancellable before the start time.
    client.delete(f"/api/events/{booking['event']['id']}", headers=admin_headers)

    response = _cancel(client, customer_headers, booking["id"])

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


def test_unknown_booking_is_not_found(client: TestClient, customer_headers: dict[str, str]) -> None:
    response = _cancel(client, customer_headers, str(uuid.uuid4()))

    assert response.status_code == 404
    assert response.json()["code"] == "BOOKING_NOT_FOUND"


def test_malformed_booking_id_is_a_validation_error(
    client: TestClient, customer_headers: dict[str, str]
) -> None:
    assert _cancel(client, customer_headers, "not-a-uuid").status_code == 422


def test_requires_sign_in(client: TestClient, booking: dict[str, Any]) -> None:
    client.cookies.clear()  # anonymous: no Authorization header and no session cookie
    assert client.post(f"/api/bookings/{booking['id']}/cancel").status_code == 401
