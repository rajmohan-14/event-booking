"""POST /api/events (admin only; ADR-015, ADR-021)."""

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.helpers import NOW, create_event, event_payload

EVENTS = "/api/events"


def test_admin_creates_an_event(client: TestClient, admin_headers: dict[str, str]) -> None:
    response = client.post(EVENTS, json=event_payload(), headers=admin_headers)

    assert response.status_code == 201
    event = response.json()
    assert set(event) == {
        "id",
        "code",
        "name",
        "venue",
        "category",
        "description",
        "starts_at",
        "ticket_price",
        "total_seats",
        "seats_available",
        "is_bookable",
    }
    assert event["code"] == "ROCK-2027"
    assert event["category"] == "concert"
    assert event["total_seats"] == event["seats_available"] == 500
    assert event["is_bookable"] is True


def test_code_is_trimmed_and_upper_cased(client: TestClient, admin_headers: dict[str, str]) -> None:
    assert create_event(client, admin_headers, code="  rock-2027 ")["code"] == "ROCK-2027"


def test_start_time_is_returned_in_utc(client: TestClient, admin_headers: dict[str, str]) -> None:
    event = create_event(client, admin_headers, starts_at="2027-02-01T19:30:00+05:30")

    assert event["starts_at"] == "2027-02-01T14:00:00Z"


@pytest.mark.parametrize(
    ("price", "returned"),
    [("1499.00", "1499.00"), (1499, "1499.00"), ("19.9", "19.90"), ("0", "0.00")],
)
def test_price_is_returned_as_an_exact_two_decimal_string(
    client: TestClient, admin_headers: dict[str, str], price: object, returned: str
) -> None:
    # Strings, never JSON floats: no client should ever parse money into a binary float.
    assert create_event(client, admin_headers, ticket_price=price)["ticket_price"] == returned


def test_duplicate_code_is_a_conflict_whatever_its_case(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    create_event(client, admin_headers, code="ROCK-2027")

    response = client.post(EVENTS, json=event_payload(code="rock-2027"), headers=admin_headers)

    assert response.status_code == 409
    assert response.json()["code"] == "EVENT_CODE_TAKEN"


def test_customers_cannot_create_events(
    client: TestClient, customer_headers: dict[str, str]
) -> None:
    response = client.post(EVENTS, json=event_payload(), headers=customer_headers)

    assert response.status_code == 403
    assert response.json()["code"] == "ADMIN_REQUIRED"


def test_anonymous_users_cannot_create_events(client: TestClient) -> None:
    client.cookies.clear()  # anonymous: no Authorization header and no session cookie
    assert client.post(EVENTS, json=event_payload()).status_code == 401


@pytest.mark.parametrize(
    "starts_at",
    [NOW - timedelta(days=1), NOW],
    ids=["in the past", "exactly now"],
)
def test_event_must_start_in_the_future(
    client: TestClient, admin_headers: dict[str, str], starts_at: Any
) -> None:
    response = client.post(
        EVENTS, json=event_payload(starts_at=starts_at.isoformat()), headers=admin_headers
    )

    assert response.status_code == 422
    assert response.json()["code"] == "EVENT_START_IN_PAST"


@pytest.mark.parametrize(
    "overrides",
    [
        {"code": "AB"},
        {"code": "ROCK 2027"},
        {"code": "R" * 33},
        {"name": "   "},
        {"venue": ""},
        {"category": "cooking"},
        {"starts_at": "2027-02-01T19:30:00"},  # no timezone: ambiguous
        {"ticket_price": "-1.00"},
        {"ticket_price": "19.999"},
        {"ticket_price": "100000000.00"},
        {"seats_available": 0},
        {"seats_available": 100_001},
        {"seats_available": "500"},
        {"seats_available": True},
        {"seats_available": 2.5},
        {"organiser": "someone"},
    ],
)
def test_invalid_event_is_rejected(
    client: TestClient, admin_headers: dict[str, str], overrides: dict[str, object]
) -> None:
    response = client.post(EVENTS, json=event_payload(**overrides), headers=admin_headers)

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_description_is_optional(client: TestClient, admin_headers: dict[str, str]) -> None:
    body = event_payload()
    del body["description"]

    response = client.post(EVENTS, json=body, headers=admin_headers)

    assert response.status_code == 201
    assert response.json()["description"] is None
