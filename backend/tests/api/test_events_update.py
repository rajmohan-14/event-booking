"""PUT /api/events/{id}: full replacement of an event's editable fields (ADR-015, ADR-021)."""

import uuid
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.clock import FixedClock
from tests.helpers import NOW, create_event, event_payload, sign_in


def _update_body(**overrides: Any) -> dict[str, Any]:
    """A valid PUT body (no seats), with any field overridden or added."""
    body = event_payload(
        name="Rock Night: Encore",
        venue="Jio World Garden, Mumbai",
        description="Moved to a bigger venue.",
        starts_at=(NOW + timedelta(days=45)).isoformat(),
        ticket_price="1999.00",
    )
    del body["seats_available"]
    return {**body, **overrides}


@pytest.fixture
def event(client: TestClient, admin_headers: dict[str, str]) -> dict[str, Any]:
    return create_event(client, admin_headers)


def _put(client: TestClient, headers: dict[str, str], event_id: str, body: dict[str, Any]) -> Any:
    return client.put(f"/api/events/{event_id}", json=body, headers=headers)


def test_admin_replaces_the_editable_fields(
    client: TestClient, admin_headers: dict[str, str], event: dict[str, Any]
) -> None:
    response = _put(client, admin_headers, event["id"], _update_body())

    assert response.status_code == 200
    updated = response.json()
    assert updated["name"] == "Rock Night: Encore"
    assert updated["venue"] == "Jio World Garden, Mumbai"
    assert updated["ticket_price"] == "1999.00"
    assert updated["starts_at"] == (NOW + timedelta(days=45)).isoformat().replace("+00:00", "Z")
    assert updated["total_seats"] == updated["seats_available"] == 500  # untouched


def test_keeping_the_same_code_is_not_a_duplicate(
    client: TestClient, admin_headers: dict[str, str], event: dict[str, Any]
) -> None:
    # The classic bug: the uniqueness check finds the event itself.
    response = _put(client, admin_headers, event["id"], _update_body(code="rock-2027"))

    assert response.status_code == 200
    assert response.json()["code"] == "ROCK-2027"


def test_taking_another_events_code_is_a_conflict(
    client: TestClient, admin_headers: dict[str, str], event: dict[str, Any]
) -> None:
    create_event(client, admin_headers, code="JAZZ-2027")

    response = _put(client, admin_headers, event["id"], _update_body(code="JAZZ-2027"))

    assert response.status_code == 409
    assert response.json()["code"] == "EVENT_CODE_TAKEN"


def test_renaming_the_code_frees_the_old_one(
    client: TestClient, admin_headers: dict[str, str], event: dict[str, Any]
) -> None:
    _put(client, admin_headers, event["id"], _update_body(code="ROCK-2027-B"))

    assert create_event(client, admin_headers, code="ROCK-2027")["code"] == "ROCK-2027"


def test_seats_cannot_be_changed_through_an_update(
    client: TestClient, admin_headers: dict[str, str], event: dict[str, Any]
) -> None:
    response = _put(client, admin_headers, event["id"], _update_body(seats_available=10))

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_an_event_that_has_started_cannot_be_edited(
    client: TestClient, admin_headers: dict[str, str], event: dict[str, Any], clock: FixedClock
) -> None:
    clock.advance(timedelta(days=31))  # the event started a day ago
    fresh_admin = sign_in(client, "admin@example.com")  # the old token has expired too

    response = _put(client, fresh_admin, event["id"], _update_body())

    assert response.status_code == 409
    assert response.json()["code"] == "EVENT_ALREADY_STARTED"


def test_an_event_cannot_be_moved_into_the_past(
    client: TestClient, admin_headers: dict[str, str], event: dict[str, Any]
) -> None:
    body = _update_body(starts_at=(NOW - timedelta(hours=1)).isoformat())

    response = _put(client, admin_headers, event["id"], body)

    assert response.status_code == 422
    assert response.json()["code"] == "EVENT_START_IN_PAST"


def test_update_is_a_full_replacement(
    client: TestClient, admin_headers: dict[str, str], event: dict[str, Any]
) -> None:
    body = _update_body()
    del body["name"]

    assert _put(client, admin_headers, event["id"], body).status_code == 422


def test_unknown_event_is_not_found(client: TestClient, admin_headers: dict[str, str]) -> None:
    response = _put(client, admin_headers, str(uuid.uuid4()), _update_body())

    assert response.status_code == 404
    assert response.json()["code"] == "EVENT_NOT_FOUND"


def test_malformed_id_is_a_validation_error(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    assert _put(client, admin_headers, "not-a-uuid", _update_body()).status_code == 422


def test_customers_cannot_edit_events(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any]
) -> None:
    response = _put(client, customer_headers, event["id"], _update_body())

    assert response.status_code == 403
