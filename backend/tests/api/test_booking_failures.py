"""A booking that fails half-way must leave no trace (ADR-005: one transaction).

The seat decrement happens before the booking row is written. If writing the booking then
fails, the decrement must be rolled back with it: seats are never lost to a failed booking.
"""

from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Booking
from app.services import booking_service
from tests.helpers import create_event


class _CorruptBooking(Booking):
    """A Booking whose total is a cent off, so the database's CHECK rejects it on commit."""

    def __init__(self, **values: Any) -> None:
        super().__init__(**values)
        self.total_price = self.total_price + Decimal("0.01")


@pytest.fixture
def failing_booking_insert(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(booking_service, "Booking", _CorruptBooking)


def test_a_failed_insert_rolls_back_the_seat_decrement(
    client: TestClient,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
    db_session: Session,
    failing_booking_insert: None,
) -> None:
    event = create_event(client, admin_headers, seats_available=10)

    response = client.post(
        f"/api/events/{event['id']}/book", json={"tickets": 3}, headers=customer_headers
    )

    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_ERROR"
    assert "total_matches" not in response.text  # no database internals leak to the client
    seats = client.get(f"/api/events/{event['id']}", headers=customer_headers).json()
    assert seats["seats_available"] == 10
    assert db_session.scalar(select(func.count()).select_from(Booking)) == 0
