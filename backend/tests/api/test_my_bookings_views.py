"""GET /api/bookings/me?view=upcoming|past|cancelled: the My Bookings tabs.

The filter runs in the database, so every tab is complete and correctly paginated (filtering
one page in the browser would silently drop bookings that live on other pages).

Each tab is ordered for how people read it:
- upcoming: soonest event first (what is next)
- past: most recent event first
- cancelled: most recently cancelled first
"""

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.clock import FixedClock
from tests.helpers import NOW, create_event, sign_in

MINE = "/api/bookings/me"


def _at(**delta: float) -> str:
    return (NOW + timedelta(**delta)).isoformat()


def _book(client: TestClient, headers: dict[str, str], event_id: str) -> Any:
    response = client.post(f"/api/events/{event_id}/book", json={"tickets": 1}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def _codes(client: TestClient, headers: dict[str, str], view: str, **params: Any) -> list[str]:
    response = client.get(MINE, params={"view": view, **params}, headers=headers)
    assert response.status_code == 200, response.text
    return [booking["event"]["code"] for booking in response.json()["items"]]


@pytest.fixture
def history(
    client: TestClient,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
    clock: FixedClock,
) -> dict[str, str]:
    """Bookings for five events; returns fresh customer headers at the final clock time.

    After the clock moves 2 days: EARLY and EARLIER have started (past), LATER and LATEST
    are upcoming, and CANCELLED-SOON was cancelled.
    """
    events = {
        code: create_event(client, admin_headers, code=code, starts_at=starts_at)
        for code, starts_at in [
            ("EARLIER", _at(hours=12)),
            ("EARLY", _at(days=1)),
            ("LATER", _at(days=20)),
            ("LATEST", _at(days=40)),
            ("CANCELLED-SOON", _at(days=10)),
        ]
    }
    for code in ["LATEST", "EARLIER", "LATER", "EARLY", "CANCELLED-SOON"]:
        booking = _book(client, customer_headers, events[code]["id"])
        clock.advance(timedelta(minutes=1))
        if code == "CANCELLED-SOON":
            cancel = client.post(f"/api/bookings/{booking['id']}/cancel", headers=customer_headers)
            assert cancel.status_code == 200
    clock.advance(timedelta(days=2))
    return sign_in(client, "customer@example.com")


def test_upcoming_lists_confirmed_bookings_soonest_event_first(
    client: TestClient, history: dict[str, str]
) -> None:
    assert _codes(client, history, "upcoming") == ["LATER", "LATEST"]


def test_past_lists_confirmed_bookings_most_recent_event_first(
    client: TestClient, history: dict[str, str]
) -> None:
    assert _codes(client, history, "past") == ["EARLY", "EARLIER"]


def test_cancelled_lists_cancelled_bookings(client: TestClient, history: dict[str, str]) -> None:
    assert _codes(client, history, "cancelled") == ["CANCELLED-SOON"]


def test_cancelled_is_ordered_by_most_recent_cancellation(
    client: TestClient,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
    clock: FixedClock,
) -> None:
    first = create_event(client, admin_headers, code="FIRST", starts_at=_at(days=5))
    second = create_event(client, admin_headers, code="SECOND", starts_at=_at(days=6))
    # Booked FIRST then SECOND, but cancelled SECOND then FIRST: "newest booking first"
    # would give SECOND, FIRST; "most recently cancelled first" must give FIRST, SECOND.
    first_booking = _book(client, customer_headers, first["id"])
    clock.advance(timedelta(minutes=1))
    second_booking = _book(client, customer_headers, second["id"])
    for booking in (second_booking, first_booking):
        clock.advance(timedelta(minutes=1))
        client.post(f"/api/bookings/{booking['id']}/cancel", headers=customer_headers)

    assert _codes(client, customer_headers, "cancelled") == ["FIRST", "SECOND"]


def test_without_a_view_every_booking_is_listed_newest_first(
    client: TestClient, history: dict[str, str]
) -> None:
    # Unchanged behaviour for existing clients.
    response = client.get(MINE, headers=history).json()

    assert [b["event"]["code"] for b in response["items"]] == [
        "CANCELLED-SOON",
        "EARLY",
        "LATER",
        "EARLIER",
        "LATEST",
    ]


def test_a_booking_moves_from_upcoming_to_past_when_its_event_starts(
    client: TestClient,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
    clock: FixedClock,
) -> None:
    event = create_event(client, admin_headers, code="TONIGHT", starts_at=_at(minutes=30))
    _book(client, customer_headers, event["id"])

    before = _codes(client, customer_headers, "upcoming")
    clock.advance(timedelta(minutes=30))  # exactly the start time
    after_upcoming = _codes(client, customer_headers, "upcoming")
    after_past = _codes(client, customer_headers, "past")

    assert before == ["TONIGHT"]
    assert after_upcoming == []
    assert after_past == ["TONIGHT"]


def test_a_booking_for_a_deleted_upcoming_event_stays_upcoming(
    client: TestClient, admin_headers: dict[str, str], customer_headers: dict[str, str]
) -> None:
    # ADR-022: it is still valid and still cancellable.
    event = create_event(client, admin_headers, code="GONE", starts_at=_at(days=3))
    other = create_event(client, admin_headers, code="OTHER", starts_at=_at(days=4))
    _book(client, customer_headers, event["id"])
    cancelled = _book(client, customer_headers, other["id"])
    client.post(f"/api/bookings/{cancelled['id']}/cancel", headers=customer_headers)
    client.delete(f"/api/events/{event['id']}", headers=admin_headers)

    assert _codes(client, customer_headers, "upcoming") == ["GONE"]


def test_each_view_is_paginated_with_its_own_total(
    client: TestClient, history: dict[str, str]
) -> None:
    page = client.get(
        MINE, params={"view": "upcoming", "page_size": 1, "page": 2}, headers=history
    ).json()

    assert [b["event"]["code"] for b in page["items"]] == ["LATEST"]
    assert page["total"] == 2


def test_an_unknown_view_is_rejected(client: TestClient, customer_headers: dict[str, str]) -> None:
    response = client.get(MINE, params={"view": "archived"}, headers=customer_headers)

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
