"""The demo namespace is reserved: only the seed command can create demo-owned records.

The demo reset (python -m app.cli seed-demo) identifies its data by email domain
(@lumen.demo) and event-code prefix (DEMO-). If a real person could register
jane@lumen.demo, or an admin could create DEMO-PARTY, the next reset would delete their
data. So the API refuses both.
"""

from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import cli
from app.core.config import Settings
from app.models import Event
from tests.helpers import NOW, event_payload


@pytest.mark.parametrize("email", ["jane@lumen.demo", "Jane@LUMEN.Demo", " jane@lumen.demo "])
def test_registration_refuses_the_demo_email_domain(client: TestClient, email: str) -> None:
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "correct horse battery", "full_name": "Jane"},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "EMAIL_DOMAIN_RESERVED"


def test_a_lookalike_domain_is_not_reserved(client: TestClient) -> None:
    response = client.post(
        "/api/auth/register",
        json={
            "email": "jane@lumen.demo.example.com",
            "password": "correct horse",
            "full_name": "J",
        },
    )

    assert response.status_code == 201


def test_create_admin_refuses_the_demo_email_domain(
    settings: Settings,
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("ADMIN_PASSWORD", "admin password 123")

    exit_code = cli.main(
        ["create-admin", "--email", "boss@lumen.demo", "--name", "Boss"], settings=settings
    )

    assert exit_code == 1
    assert "reserved" in capsys.readouterr().err


@pytest.mark.parametrize("code", ["DEMO-PARTY", "demo-party", " Demo-Party "])
def test_admins_cannot_create_events_with_the_demo_prefix(
    client: TestClient, admin_headers: dict[str, str], code: str
) -> None:
    response = client.post("/api/events", json=event_payload(code=code), headers=admin_headers)

    assert response.status_code == 422
    assert response.json()["code"] == "EVENT_CODE_RESERVED"


def test_admins_cannot_rename_an_event_into_the_demo_prefix(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    event = client.post("/api/events", json=event_payload(), headers=admin_headers).json()
    body = event_payload(code="DEMO-TAKEOVER")
    del body["seats_available"]

    response = client.put(f"/api/events/{event['id']}", json=body, headers=admin_headers)

    assert response.status_code == 422
    assert response.json()["code"] == "EVENT_CODE_RESERVED"


def test_a_seeded_demo_event_can_still_be_edited_under_its_own_code(
    client: TestClient, admin_headers: dict[str, str], db_session: Session
) -> None:
    # The demo admin must be able to try editing the demo events.
    seeded = Event(
        code="DEMO-JAZZ",
        name="Jazz on the Terrace",
        venue="The Foundry, Mumbai",
        category="concert",
        starts_at=NOW + timedelta(days=10),
        ticket_price=Decimal("900.00"),
        total_seats=40,
        seats_available=40,
    )
    db_session.add(seeded)
    db_session.commit()
    body: dict[str, Any] = event_payload(code="DEMO-JAZZ", name="Jazz on the Rooftop")
    del body["seats_available"]

    response = client.put(f"/api/events/{seeded.id}", json=body, headers=admin_headers)

    assert response.status_code == 200
    assert response.json()["name"] == "Jazz on the Rooftop"
