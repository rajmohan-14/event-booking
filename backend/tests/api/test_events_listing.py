"""GET /api/events (upcoming events, paginated) and GET /api/events/{id}."""

import uuid
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.clock import FixedClock
from tests.helpers import NOW, create_event

EVENTS = "/api/events"


def _codes(page: dict[str, Any]) -> list[str]:
    return [event["code"] for event in page["items"]]


def _starting_in(delta: timedelta) -> str:
    return (NOW + delta).isoformat()


def test_listing_requires_sign_in(client: TestClient) -> None:
    client.cookies.clear()  # anonymous: no Authorization header and no session cookie
    # The spec lists event browsing under "Protected" (ADR-016).
    response = client.get(EVENTS)

    assert response.status_code == 401
    assert response.json()["code"] == "NOT_AUTHENTICATED"


def test_lists_upcoming_events_soonest_first(
    client: TestClient, admin_headers: dict[str, str], customer_headers: dict[str, str]
) -> None:
    create_event(client, admin_headers, code="LATER", starts_at=_starting_in(timedelta(days=20)))
    create_event(client, admin_headers, code="SOONER", starts_at=_starting_in(timedelta(days=2)))

    page = client.get(EVENTS, headers=customer_headers).json()

    assert _codes(page) == ["SOONER", "LATER"]
    assert page["total"] == 2
    assert page["page"] == 1
    assert page["page_size"] == 20


def test_events_that_have_started_are_not_listed(
    client: TestClient,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
    clock: FixedClock,
) -> None:
    create_event(
        client, admin_headers, code="TONIGHT", starts_at=_starting_in(timedelta(minutes=30))
    )
    create_event(client, admin_headers, code="NEXT-WEEK", starts_at=_starting_in(timedelta(days=7)))
    clock.advance(timedelta(minutes=45))  # TONIGHT has started; tokens are still valid

    assert _codes(client.get(EVENTS, headers=customer_headers).json()) == ["NEXT-WEEK"]


def test_deleted_events_are_not_listed(
    client: TestClient, admin_headers: dict[str, str], customer_headers: dict[str, str]
) -> None:
    kept = create_event(client, admin_headers, code="KEPT")
    gone = create_event(client, admin_headers, code="GONE")
    client.delete(f"{EVENTS}/{gone['id']}", headers=admin_headers)

    assert _codes(client.get(EVENTS, headers=customer_headers).json()) == [kept["code"]]


def test_events_starting_together_are_ordered_by_code(
    client: TestClient, admin_headers: dict[str, str], customer_headers: dict[str, str]
) -> None:
    # A total order: pages never overlap or skip events that start at the same time.
    same_time = _starting_in(timedelta(days=5))
    for code in ["CHARLIE", "ALPHA", "BRAVO"]:
        create_event(client, admin_headers, code=code, starts_at=same_time)

    assert _codes(client.get(EVENTS, headers=customer_headers).json()) == [
        "ALPHA",
        "BRAVO",
        "CHARLIE",
    ]


def test_pages_split_the_listing(
    client: TestClient, admin_headers: dict[str, str], customer_headers: dict[str, str]
) -> None:
    for day in range(1, 6):
        create_event(
            client, admin_headers, code=f"DAY-{day}", starts_at=_starting_in(timedelta(days=day))
        )

    first = client.get(EVENTS, params={"page": 1, "page_size": 2}, headers=customer_headers).json()
    third = client.get(EVENTS, params={"page": 3, "page_size": 2}, headers=customer_headers).json()
    beyond = client.get(EVENTS, params={"page": 4, "page_size": 2}, headers=customer_headers).json()

    assert _codes(first) == ["DAY-1", "DAY-2"]
    assert _codes(third) == ["DAY-5"]
    assert beyond["items"] == []
    assert first["total"] == third["total"] == beyond["total"] == 5


@pytest.mark.parametrize(
    "params",
    [{"page": 0}, {"page_size": 0}, {"page_size": 101}, {"page": "first"}],
)
def test_invalid_pagination_is_rejected(
    client: TestClient, customer_headers: dict[str, str], params: dict[str, int | str]
) -> None:
    response = client.get(EVENTS, params=params, headers=customer_headers)

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_event_detail(
    client: TestClient, admin_headers: dict[str, str], customer_headers: dict[str, str]
) -> None:
    created = create_event(client, admin_headers)

    response = client.get(f"{EVENTS}/{created['id']}", headers=customer_headers)

    assert response.status_code == 200
    assert response.json() == created


def test_detail_of_a_started_event_is_shown_but_not_bookable(
    client: TestClient,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
    clock: FixedClock,
) -> None:
    # Customers follow links to past events from their bookings.
    created = create_event(client, admin_headers, starts_at=_starting_in(timedelta(minutes=30)))
    clock.advance(timedelta(minutes=45))

    event = client.get(f"{EVENTS}/{created['id']}", headers=customer_headers).json()

    assert event["is_bookable"] is False


def test_detail_of_a_deleted_event_is_not_found(
    client: TestClient, admin_headers: dict[str, str], customer_headers: dict[str, str]
) -> None:
    created = create_event(client, admin_headers)
    client.delete(f"{EVENTS}/{created['id']}", headers=admin_headers)

    response = client.get(f"{EVENTS}/{created['id']}", headers=customer_headers)

    assert response.status_code == 404
    assert response.json()["code"] == "EVENT_NOT_FOUND"


def test_detail_of_an_unknown_event_is_not_found(
    client: TestClient, customer_headers: dict[str, str]
) -> None:
    assert client.get(f"{EVENTS}/{uuid.uuid4()}", headers=customer_headers).status_code == 404
