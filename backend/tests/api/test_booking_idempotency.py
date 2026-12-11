"""Idempotency-Key on POST /api/events/{id}/book (ADR-007, ADR-022).

The realistic failure: the server commits a booking but the response is lost (timeout,
dropped connection, double click). The client retries with the same key and must get the
booking that already exists, never a second one.
"""

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.clock import FixedClock
from tests.helpers import bearer, create_event, register, sign_in


@pytest.fixture
def event(client: TestClient, admin_headers: dict[str, str]) -> dict[str, Any]:
    return create_event(client, admin_headers, seats_available=10)


def _book(
    client: TestClient,
    headers: dict[str, str],
    event_id: str,
    tickets: int,
    key: str | None = None,
) -> Any:
    extra = {"Idempotency-Key": key} if key is not None else {}
    return client.post(
        f"/api/events/{event_id}/book", json={"tickets": tickets}, headers=headers | extra
    )


def _seats_left(client: TestClient, headers: dict[str, str], event_id: str) -> int:
    seats: int = client.get(f"/api/events/{event_id}", headers=headers).json()["seats_available"]
    return seats


def test_a_retry_with_the_same_key_returns_the_original_booking(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any]
) -> None:
    first = _book(client, customer_headers, event["id"], 2, key="checkout-7f3a")
    retry = _book(client, customer_headers, event["id"], 2, key="checkout-7f3a")

    assert first.status_code == 201
    assert retry.status_code == 200
    assert retry.headers["idempotent-replayed"] == "true"
    assert "idempotent-replayed" not in first.headers
    assert retry.json() == first.json()
    assert _seats_left(client, customer_headers, event["id"]) == 8  # taken once


def test_requests_without_a_key_are_independent(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any]
) -> None:
    # The key is optional: plain requests behave exactly as the assignment describes.
    first = _book(client, customer_headers, event["id"], 2)
    second = _book(client, customer_headers, event["id"], 2)

    assert first.status_code == second.status_code == 201
    assert first.json()["id"] != second.json()["id"]
    assert _seats_left(client, customer_headers, event["id"]) == 6


def test_a_retry_succeeds_even_after_the_event_sold_out(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any]
) -> None:
    # The first request took the last seats; its retry must not be told "sold out".
    first = _book(client, customer_headers, event["id"], 10, key="last-seats")
    retry = _book(client, customer_headers, event["id"], 10, key="last-seats")

    assert retry.status_code == 200
    assert retry.json()["id"] == first.json()["id"]


def test_a_retry_succeeds_even_after_the_event_started(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any], clock: FixedClock
) -> None:
    first = _book(client, customer_headers, event["id"], 1, key="slow-network")
    clock.advance(timedelta(days=31))
    fresh = sign_in(client, "customer@example.com")

    retry = _book(client, fresh, event["id"], 1, key="slow-network")

    assert retry.status_code == 200
    assert retry.json()["id"] == first.json()["id"]


@pytest.mark.parametrize("change", ["tickets", "event"])
def test_reusing_a_key_for_a_different_request_is_refused(
    client: TestClient,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
    event: dict[str, Any],
    change: str,
) -> None:
    _book(client, customer_headers, event["id"], 2, key="reused")
    other_event = create_event(client, admin_headers, code="OTHER")
    target, tickets = (event["id"], 3) if change == "tickets" else (other_event["id"], 2)

    response = _book(client, customer_headers, target, tickets, key="reused")

    assert response.status_code == 422
    assert response.json()["code"] == "IDEMPOTENCY_KEY_REUSED"
    assert _seats_left(client, customer_headers, event["id"]) == 8
    assert _seats_left(client, customer_headers, other_event["id"]) == 500


def test_keys_belong_to_one_user(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any]
) -> None:
    other_customer = bearer(register(client, email="other@example.com")["access_token"])

    mine = _book(client, customer_headers, event["id"], 1, key="same-key")
    theirs = _book(client, other_customer, event["id"], 1, key="same-key")

    assert mine.status_code == theirs.status_code == 201
    assert mine.json()["id"] != theirs.json()["id"]


@pytest.mark.parametrize("key", ["", "x" * 65, "has spaces", "path/like", "semi;colon"])
def test_malformed_keys_are_rejected(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any], key: str
) -> None:
    response = _book(client, customer_headers, event["id"], 1, key=key)

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert _seats_left(client, customer_headers, event["id"]) == 10
