"""POST /api/events/{id}/book (ADR-005, ADR-008, ADR-022)."""

import uuid
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import FixedClock
from app.models import Booking
from tests.helpers import NOW, create_event, sign_in


@pytest.fixture
def event(client: TestClient, admin_headers: dict[str, str]) -> dict[str, Any]:
    """1499.00 per ticket, 10 seats, starting 30 days after NOW."""
    return create_event(client, admin_headers, ticket_price="1499.00", seats_available=10)


def _book(client: TestClient, headers: dict[str, str], event_id: str, body: Any) -> Any:
    return client.post(f"/api/events/{event_id}/book", json=body, headers=headers)


def _seats_left(client: TestClient, headers: dict[str, str], event_id: str) -> int:
    seats: int = client.get(f"/api/events/{event_id}", headers=headers).json()["seats_available"]
    return seats


def test_customer_books_tickets(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any]
) -> None:
    response = _book(client, customer_headers, event["id"], {"tickets": 3})

    assert response.status_code == 201
    booking = response.json()
    assert set(booking) == {
        "id",
        "event",
        "tickets",
        "unit_price",
        "total_price",
        "status",
        "booked_at",
        "cancelled_at",
        "can_cancel",
    }
    assert booking["tickets"] == 3
    assert booking["unit_price"] == "1499.00"
    assert booking["total_price"] == "4497.00"
    assert booking["status"] == "confirmed"
    assert booking["booked_at"] == NOW.isoformat().replace("+00:00", "Z")
    assert booking["cancelled_at"] is None
    assert booking["can_cancel"] is True
    assert booking["event"] == {
        "id": event["id"],
        "code": event["code"],
        "name": event["name"],
        "venue": event["venue"],
        "category": event["category"],
        "starts_at": event["starts_at"],
    }


def test_booking_takes_the_seats(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any]
) -> None:
    _book(client, customer_headers, event["id"], {"tickets": 3})

    assert _seats_left(client, customer_headers, event["id"]) == 7


def test_total_is_exact_decimal_arithmetic(
    client: TestClient, admin_headers: dict[str, str], customer_headers: dict[str, str]
) -> None:
    cheap = create_event(client, admin_headers, code="CHEAP", ticket_price="19.99")

    booking = _book(client, customer_headers, cheap["id"], {"tickets": 3}).json()

    assert booking["total_price"] == "59.97"  # a float would give 59.97000000000001


def test_the_last_seats_can_be_booked_and_the_event_stays_listed_as_sold_out(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any]
) -> None:
    response = _book(client, customer_headers, event["id"], {"tickets": 10})

    assert response.status_code == 201
    listed = client.get("/api/events", headers=customer_headers).json()["items"]
    assert [(e["code"], e["seats_available"], e["is_bookable"]) for e in listed] == [
        (event["code"], 0, False)
    ]


def test_more_tickets_than_seats_is_refused_and_nothing_changes(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any]
) -> None:
    response = _book(client, customer_headers, event["id"], {"tickets": 11})

    assert response.status_code == 409
    assert response.json()["code"] == "INSUFFICIENT_SEATS"
    assert "10" in response.json()["detail"]  # tells the user how many are left
    assert _seats_left(client, customer_headers, event["id"]) == 10


def test_a_sold_out_event_is_refused(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any]
) -> None:
    _book(client, customer_headers, event["id"], {"tickets": 10})

    response = _book(client, customer_headers, event["id"], {"tickets": 1})

    assert response.status_code == 409
    assert response.json()["code"] == "EVENT_SOLD_OUT"


def test_an_absurd_ticket_count_is_refused_cleanly(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any]
) -> None:
    # Refused as "not enough seats", never an overflow or a 500.
    response = _book(client, customer_headers, event["id"], {"tickets": 10**15})

    assert response.status_code == 409
    assert response.json()["code"] == "INSUFFICIENT_SEATS"


@pytest.mark.parametrize(
    "delta", [timedelta(0), timedelta(minutes=1)], ids=["exactly at the start", "after"]
)
def test_an_event_that_has_started_cannot_be_booked(
    client: TestClient, event: dict[str, Any], clock: FixedClock, delta: timedelta
) -> None:
    clock.advance(timedelta(days=30) + delta)  # the event starts NOW + 30 days
    register_and_sign_in = sign_in_new_customer(client)

    response = _book(client, register_and_sign_in, event["id"], {"tickets": 1})

    assert response.status_code == 409
    assert response.json()["code"] == "EVENT_ALREADY_STARTED"


def test_a_deleted_event_cannot_be_booked(
    client: TestClient,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
    event: dict[str, Any],
) -> None:
    client.delete(f"/api/events/{event['id']}", headers=admin_headers)

    response = _book(client, customer_headers, event["id"], {"tickets": 1})

    assert response.status_code == 404
    assert response.json()["code"] == "EVENT_NOT_FOUND"


def test_an_unknown_event_cannot_be_booked(
    client: TestClient, customer_headers: dict[str, str]
) -> None:
    assert _book(client, customer_headers, str(uuid.uuid4()), {"tickets": 1}).status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"tickets": 0},
        {"tickets": -1},
        {"tickets": 2.5},
        {"tickets": "2"},
        {"tickets": True},
        {"tickets": None},
        {},
        {"tickets": 2, "discount": "100%"},
    ],
)
def test_invalid_ticket_count_is_refused_and_nothing_changes(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any], body: Any
) -> None:
    response = _book(client, customer_headers, event["id"], body)

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert _seats_left(client, customer_headers, event["id"]) == 10


def test_booking_requires_sign_in(client: TestClient, event: dict[str, Any]) -> None:
    client.cookies.clear()  # anonymous: no Authorization header and no session cookie
    assert client.post(f"/api/events/{event['id']}/book", json={"tickets": 1}).status_code == 401


def test_later_price_changes_do_not_alter_a_booking(
    client: TestClient,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
    event: dict[str, Any],
    db_session: Session,
) -> None:
    booked = _book(client, customer_headers, event["id"], {"tickets": 2}).json()
    edit = {k: v for k, v in event.items() if k in {"code", "name", "venue", "category"}}
    edit |= {"starts_at": event["starts_at"], "ticket_price": "2999.00"}
    assert (
        client.put(f"/api/events/{event['id']}", json=edit, headers=admin_headers).status_code
        == 200
    )

    stored = db_session.scalar(select(Booking).where(Booking.id == uuid.UUID(booked["id"])))

    assert stored is not None
    assert str(stored.unit_price) == "1499.00"
    assert str(stored.total_price) == "2998.00"


def sign_in_new_customer(client: TestClient) -> dict[str, str]:
    """A customer whose token is valid at the test clock's current time."""
    client.post(
        "/api/auth/register",
        json={
            "email": "late@example.com",
            "password": "correct horse battery",
            "full_name": "Late Comer",
        },
    )
    return sign_in(client, "late@example.com")
