"""DELETE /api/events/{id}: a soft delete (ADR-014)."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Event
from tests.helpers import NOW, create_event, event_payload


@pytest.fixture
def event(client: TestClient, admin_headers: dict[str, str]) -> dict[str, Any]:
    return create_event(client, admin_headers)


def _delete(client: TestClient, headers: dict[str, str], event_id: str) -> Any:
    return client.delete(f"/api/events/{event_id}", headers=headers)


def test_admin_deletes_an_event(
    client: TestClient, admin_headers: dict[str, str], event: dict[str, Any]
) -> None:
    response = _delete(client, admin_headers, event["id"])

    assert response.status_code == 204
    assert response.content == b""


def test_the_row_is_kept_and_marked_deleted(
    client: TestClient, admin_headers: dict[str, str], event: dict[str, Any], db_session: Session
) -> None:
    # Bookings reference the event; deleting the row would destroy their history.
    _delete(client, admin_headers, event["id"])

    stored = db_session.scalar(select(Event).where(Event.id == uuid.UUID(event["id"])))
    assert stored is not None
    assert stored.deleted_at == NOW


def test_a_deleted_event_can_no_longer_be_edited_or_deleted(
    client: TestClient, admin_headers: dict[str, str], event: dict[str, Any]
) -> None:
    _delete(client, admin_headers, event["id"])
    valid_edit = event_payload()
    del valid_edit["seats_available"]

    edit = client.put(f"/api/events/{event['id']}", json=valid_edit, headers=admin_headers)
    again = _delete(client, admin_headers, event["id"])

    assert edit.status_code == again.status_code == 404
    assert edit.json()["code"] == again.json()["code"] == "EVENT_NOT_FOUND"


def test_a_deleted_events_code_stays_reserved(
    client: TestClient, admin_headers: dict[str, str], event: dict[str, Any]
) -> None:
    # Old bookings and tickets still show this code; reusing it would make them ambiguous.
    _delete(client, admin_headers, event["id"])

    response = client.post(
        "/api/events", json=event_payload(code=event["code"]), headers=admin_headers
    )

    assert response.status_code == 409
    assert response.json()["code"] == "EVENT_CODE_TAKEN"


def test_unknown_event_is_not_found(client: TestClient, admin_headers: dict[str, str]) -> None:
    assert _delete(client, admin_headers, str(uuid.uuid4())).status_code == 404


def test_customers_cannot_delete_events(
    client: TestClient, customer_headers: dict[str, str], event: dict[str, Any]
) -> None:
    assert _delete(client, customer_headers, event["id"]).status_code == 403
