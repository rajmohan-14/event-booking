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


def _seeded_demo_event(db_session: Session, code: str = "DEMO-JAZZ") -> Event:
    """A demo event as the seed command creates it: directly, bypassing the API's refusal."""
    seeded = Event(
        code=code,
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
    return seeded


def _update_body(**overrides: Any) -> dict[str, Any]:
    body = event_payload(**overrides)
    del body["seats_available"]
    return body


def test_a_seeded_demo_event_can_still_be_edited_under_its_own_code(
    client: TestClient, admin_headers: dict[str, str], db_session: Session
) -> None:
    # The demo admin must be able to try editing the demo events.
    seeded = _seeded_demo_event(db_session)
    body = _update_body(code="DEMO-JAZZ", name="Jazz on the Rooftop")

    response = client.put(f"/api/events/{seeded.id}", json=body, headers=admin_headers)

    assert response.status_code == 200
    assert response.json()["name"] == "Jazz on the Rooftop"


# "DEMO" and "DEMOJAZZ" lack the hyphen, so they are outside the prefix too.
@pytest.mark.parametrize("code", ["JAZZ", "jazz-2027", "DEM0-JAZZ", "DEMO", "DEMOJAZZ"])
def test_a_demo_event_cannot_be_renamed_out_of_the_demo_namespace(
    client: TestClient, admin_headers: dict[str, str], db_session: Session, code: str
) -> None:
    # Otherwise the demo admin could turn a demo event into a "real" one that every
    # later reset leaves behind: the reset recognises demo events only by their code.
    seeded = _seeded_demo_event(db_session)

    response = client.put(
        f"/api/events/{seeded.id}", json=_update_body(code=code), headers=admin_headers
    )

    assert response.status_code == 422
    assert response.json()["code"] == "EVENT_CODE_RESERVED"
    db_session.refresh(seeded)
    assert seeded.code == "DEMO-JAZZ"


def test_a_demo_event_can_move_to_another_demo_code(
    client: TestClient, admin_headers: dict[str, str], db_session: Session
) -> None:
    # It stays demo-owned, so the next reset still removes it.
    seeded = _seeded_demo_event(db_session)

    response = client.put(
        f"/api/events/{seeded.id}", json=_update_body(code=" demo-rooftop "), headers=admin_headers
    )

    assert response.status_code == 200
    assert response.json()["code"] == "DEMO-ROOFTOP"


def test_a_demo_event_cannot_take_another_demo_events_code(
    client: TestClient, admin_headers: dict[str, str], db_session: Session
) -> None:
    seeded = _seeded_demo_event(db_session)
    _seeded_demo_event(db_session, code="DEMO-COMEDY")

    response = client.put(
        f"/api/events/{seeded.id}", json=_update_body(code="DEMO-COMEDY"), headers=admin_headers
    )

    assert response.status_code == 409
    assert response.json()["code"] == "EVENT_CODE_TAKEN"


@pytest.mark.parametrize("code", ["DEMO-" + "X" * 28, "DEMO-JAZZ_2", "DEMO-JAZZ 2"])
def test_a_new_demo_code_must_still_be_a_valid_code(
    client: TestClient, admin_headers: dict[str, str], db_session: Session, code: str
) -> None:
    seeded = _seeded_demo_event(db_session)

    response = client.put(
        f"/api/events/{seeded.id}", json=_update_body(code=code), headers=admin_headers
    )

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
