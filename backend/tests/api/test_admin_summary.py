"""GET /api/admin/summary: totals across every event, computed by the database.

Summing the figures of one page of /api/admin/events would be wrong as soon as there is a
second page, so the dashboard's headline numbers have their own endpoint.

- revenue, tickets_sold: confirmed bookings of every event, deleted ones included (their
  bookings stay valid, ADR-022, so that money was really taken)
- confirmed_bookings, cancelled_bookings: booking counts
- upcoming_events, upcoming_capacity, upcoming_seats_available: live (not deleted, not
  started) events only - what the admin can still sell
"""

from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.clock import FixedClock
from tests.helpers import NOW, bearer, create_event, register, sign_in

SUMMARY = "/api/admin/summary"


def _book(client: TestClient, headers: dict[str, str], event_id: str, tickets: int) -> Any:
    response = client.post(
        f"/api/events/{event_id}/book", json={"tickets": tickets}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_an_empty_system_reports_zeros(client: TestClient, admin_headers: dict[str, str]) -> None:
    assert client.get(SUMMARY, headers=admin_headers).json() == {
        "revenue": "0.00",
        "tickets_sold": 0,
        "confirmed_bookings": 0,
        "cancelled_bookings": 0,
        "upcoming_events": 0,
        "upcoming_capacity": 0,
        "upcoming_seats_available": 0,
    }


@pytest.fixture
def activity(
    client: TestClient,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
    clock: FixedClock,
) -> dict[str, str]:
    """Returns fresh admin headers after the clock has moved.

    TONIGHT (100.00 x 10 seats, starts in 30 min): 3 tickets booked -> becomes past
    ROCK (1499.00 x 100 seats): 4 booked + 2 booked then cancelled
    GONE (500.00 x 20 seats): 1 booked, then the event is deleted
    QUIET (0.00 x 50 seats): nothing booked
    """
    tonight = create_event(
        client,
        admin_headers,
        code="TONIGHT",
        ticket_price="100.00",
        seats_available=10,
        starts_at=(NOW + timedelta(minutes=30)).isoformat(),
    )
    rock = create_event(
        client, admin_headers, code="ROCK", ticket_price="1499.00", seats_available=100
    )
    gone = create_event(
        client, admin_headers, code="GONE", ticket_price="500.00", seats_available=20
    )
    create_event(client, admin_headers, code="QUIET", ticket_price="0.00", seats_available=50)

    _book(client, customer_headers, tonight["id"], 3)
    _book(client, customer_headers, rock["id"], 4)
    cancelled = _book(client, customer_headers, rock["id"], 2)
    client.post(f"/api/bookings/{cancelled['id']}/cancel", headers=customer_headers)
    _book(client, customer_headers, gone["id"], 1)
    client.delete(f"/api/events/{gone['id']}", headers=admin_headers)

    clock.advance(timedelta(hours=1))  # TONIGHT has started; tokens have expired
    return sign_in(client, "admin@example.com")


def test_totals_count_confirmed_bookings_of_every_event(
    client: TestClient, activity: dict[str, str]
) -> None:
    summary = client.get(SUMMARY, headers=activity).json()

    # 3 x 100.00 + 4 x 1499.00 + 1 x 500.00 (deleted event, booking still valid)
    assert summary["revenue"] == "6796.00"
    assert summary["tickets_sold"] == 3 + 4 + 1
    assert summary["confirmed_bookings"] == 3
    assert summary["cancelled_bookings"] == 1


def test_capacity_counts_only_live_upcoming_events(
    client: TestClient, activity: dict[str, str]
) -> None:
    summary = client.get(SUMMARY, headers=activity).json()

    # ROCK and QUIET: TONIGHT has started and GONE is deleted.
    assert summary["upcoming_events"] == 2
    assert summary["upcoming_capacity"] == 100 + 50
    assert summary["upcoming_seats_available"] == 96 + 50


def test_revenue_agrees_with_the_per_event_figures(
    client: TestClient, activity: dict[str, str]
) -> None:
    summary = client.get(SUMMARY, headers=activity).json()
    events = client.get("/api/admin/events", headers=activity).json()["items"]

    assert Decimal(summary["revenue"]) == sum(Decimal(event["revenue"]) for event in events)
    assert summary["tickets_sold"] == sum(event["seats_sold"] for event in events)


def test_customers_cannot_see_the_summary(client: TestClient) -> None:
    customer = bearer(register(client, email="nosy@example.com")["access_token"])

    response = client.get(SUMMARY, headers=customer)

    assert response.status_code == 403
    assert response.json()["code"] == "ADMIN_REQUIRED"


def test_requires_sign_in(client: TestClient) -> None:
    client.cookies.clear()  # anonymous: no Authorization header and no session cookie
    assert client.get(SUMMARY).status_code == 401
