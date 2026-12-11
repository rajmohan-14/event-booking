"""GET /api/bookings/me: the signed-in user's bookings, newest first."""

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.clock import FixedClock
from tests.helpers import bearer, create_event, register, sign_in

MINE = "/api/bookings/me"


@pytest.fixture
def event(client: TestClient, admin_headers: dict[str, str]) -> dict[str, Any]:
    return create_event(client, admin_headers, seats_available=50)


def _book(client: TestClient, headers: dict[str, str], event_id: str, tickets: int) -> Any:
    response = client.post(
        f"/api/events/{event_id}/book", json={"tickets": tickets}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_a_new_user_has_no_bookings(client: TestClient, customer_headers: dict[str, str]) -> None:
    assert client.get(MINE, headers=customer_headers).json() == {
        "items": [],
        "page": 1,
        "page_size": 20,
        "total": 0,
    }


def test_lists_my_bookings_newest_first(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any], clock: FixedClock
) -> None:
    first = _book(client, customer_headers, event["id"], 1)
    clock.advance(timedelta(minutes=5))
    second = _book(client, customer_headers, event["id"], 2)

    page = client.get(MINE, headers=customer_headers).json()

    assert page["items"] == [second, first]
    assert page["total"] == 2


def test_never_shows_other_users_bookings(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any]
) -> None:
    someone_else = bearer(register(client, email="other@example.com")["access_token"])
    _book(client, someone_else, event["id"], 4)
    mine = _book(client, customer_headers, event["id"], 1)

    assert client.get(MINE, headers=customer_headers).json()["items"] == [mine]


def test_bookings_of_a_deleted_event_are_still_listed(
    client: TestClient,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
    event: dict[str, Any],
) -> None:
    # ADR-022: existing bookings stay valid when an admin deletes the event.
    booking = _book(client, customer_headers, event["id"], 1)
    client.delete(f"/api/events/{event['id']}", headers=admin_headers)

    assert client.get(MINE, headers=customer_headers).json()["items"] == [booking]


def test_bookings_cannot_be_cancelled_once_the_event_has_started(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any], clock: FixedClock
) -> None:
    _book(client, customer_headers, event["id"], 1)
    clock.advance(timedelta(days=31))

    [booking] = client.get(MINE, headers=sign_in(client, "customer@example.com")).json()["items"]

    assert booking["can_cancel"] is False


def test_bookings_are_paginated(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any], clock: FixedClock
) -> None:
    for _ in range(3):
        _book(client, customer_headers, event["id"], 1)
        clock.advance(timedelta(minutes=1))

    page = client.get(MINE, params={"page": 2, "page_size": 2}, headers=customer_headers).json()

    assert len(page["items"]) == 1
    assert page["total"] == 3


def test_requires_sign_in(client: TestClient) -> None:
    client.cookies.clear()  # anonymous: no Authorization header and no session cookie
    assert client.get(MINE).status_code == 401
