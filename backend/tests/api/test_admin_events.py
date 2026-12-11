"""GET /api/admin/events: every event with its sales figures (admin only)."""

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.clock import FixedClock
from tests.helpers import NOW, bearer, create_event, register, sign_in

ADMIN_EVENTS = "/api/admin/events"


def _book(client: TestClient, headers: dict[str, str], event_id: str, tickets: int) -> Any:
    response = client.post(
        f"/api/events/{event_id}/book", json={"tickets": tickets}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


def _by_code(page: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {event["code"]: event for event in page["items"]}


@pytest.fixture
def sales(
    client: TestClient, admin_headers: dict[str, str], customer_headers: dict[str, str]
) -> None:
    """ROCK: 3 + 2 tickets booked, the 2 then cancelled. QUIET: nothing booked."""
    rock = create_event(
        client, admin_headers, code="ROCK", ticket_price="1499.00", seats_available=100
    )
    create_event(client, admin_headers, code="QUIET", seats_available=50)
    _book(client, customer_headers, rock["id"], 3)
    second = _book(client, customer_headers, rock["id"], 2)
    client.post(f"/api/bookings/{second['id']}/cancel", headers=customer_headers)


def test_shows_seats_sold_and_revenue_from_confirmed_bookings_only(
    client: TestClient, admin_headers: dict[str, str], sales: None
) -> None:
    events = _by_code(client.get(ADMIN_EVENTS, headers=admin_headers).json())

    assert events["ROCK"]["seats_sold"] == 3
    assert events["ROCK"]["revenue"] == "4497.00"
    assert events["QUIET"]["seats_sold"] == 0
    assert events["QUIET"]["revenue"] == "0.00"


def test_seats_always_balance(
    client: TestClient, admin_headers: dict[str, str], sales: None
) -> None:
    # The invariant from docs/database.md, checked end to end through the API.
    for event in client.get(ADMIN_EVENTS, headers=admin_headers).json()["items"]:
        assert event["total_seats"] == event["seats_available"] + event["seats_sold"]


def test_includes_past_and_deleted_events(
    client: TestClient, admin_headers: dict[str, str], clock: FixedClock
) -> None:
    create_event(
        client, admin_headers, code="SOON", starts_at=(NOW + timedelta(hours=1)).isoformat()
    )
    gone = create_event(client, admin_headers, code="GONE")
    client.delete(f"/api/events/{gone['id']}", headers=admin_headers)
    clock.advance(timedelta(days=1))
    fresh_admin = sign_in(client, "admin@example.com")

    events = _by_code(client.get(ADMIN_EVENTS, headers=fresh_admin).json())

    assert set(events) == {"SOON", "GONE"}
    assert events["SOON"]["is_deleted"] is False
    assert events["SOON"]["is_bookable"] is False  # it has started
    assert events["GONE"]["is_deleted"] is True


def test_latest_starting_events_come_first(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    for code, days in [("EARLY", 2), ("LATE", 20), ("MIDDLE", 10)]:
        create_event(
            client, admin_headers, code=code, starts_at=(NOW + timedelta(days=days)).isoformat()
        )

    page = client.get(ADMIN_EVENTS, headers=admin_headers).json()

    assert [event["code"] for event in page["items"]] == ["LATE", "MIDDLE", "EARLY"]


def test_is_paginated(client: TestClient, admin_headers: dict[str, str]) -> None:
    for day in range(1, 4):
        create_event(
            client,
            admin_headers,
            code=f"DAY-{day}",
            starts_at=(NOW + timedelta(days=day)).isoformat(),
        )

    page = client.get(ADMIN_EVENTS, params={"page_size": 2, "page": 2}, headers=admin_headers)

    assert [event["code"] for event in page.json()["items"]] == ["DAY-1"]
    assert page.json()["total"] == 3


def test_customers_cannot_see_sales(client: TestClient) -> None:
    customer = bearer(register(client, email="nosy@example.com")["access_token"])

    response = client.get(ADMIN_EVENTS, headers=customer)

    assert response.status_code == 403
    assert response.json()["code"] == "ADMIN_REQUIRED"


def test_requires_sign_in(client: TestClient) -> None:
    client.cookies.clear()  # anonymous: no Authorization header and no session cookie
    assert client.get(ADMIN_EVENTS).status_code == 401
