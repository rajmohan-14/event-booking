"""The demo seed (ADR-024), against the real PostgreSQL test database.

reset_demo() replaces demo-owned data - users at the demo email domain, events with the
DEMO- code prefix, and bookings made by demo users - in one transaction. It must:
- produce a useful, consistent demo, the same every time it runs;
- never touch anything that belongs to a real user;
- refuse, changing nothing at all, if a real customer has booked a demo event;
- leave every event's seats balanced.
"""

from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from app import cli
from app.core.clock import FixedClock
from app.core.config import Settings
from app.core.demo import DEMO_EVENT_CODE_PREFIX, is_demo_email
from app.services import demo_service
from app.services.demo_service import (
    DEMO_ADMIN,
    DEMO_EVALUATOR,
    DemoResetBlockedError,
    reset_demo,
)
from tests.helpers import bearer, create_event, register

NOW = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)  # matches the API tests' fixed clock


def _seed(engine: Engine, now: datetime = NOW) -> demo_service.DemoReport:
    with Session(engine) as session:
        return reset_demo(session, FixedClock(now))


def _dump(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    """Every column of every row of every application table, in a stable order."""
    with engine.connect() as connection:
        return {
            table: [
                tuple(row) for row in connection.execute(text(f"SELECT * FROM {table} ORDER BY id"))
            ]
            for table in ("users", "events", "bookings")
        }


def _logical(engine: Engine) -> list[tuple[Any, ...]]:
    """The demo's content without generated ids and password hashes: what must repeat."""
    with engine.connect() as connection:
        users = connection.execute(
            text("SELECT email, full_name, role FROM users ORDER BY email")
        ).all()
        events = connection.execute(
            text(
                "SELECT code, name, venue, category, starts_at, ticket_price, total_seats, "
                "seats_available, deleted_at FROM events ORDER BY code"
            )
        ).all()
        bookings = connection.execute(
            text(
                "SELECT u.email, e.code, b.tickets, b.unit_price, b.total_price, b.status, "
                "b.created_at, b.cancelled_at FROM bookings b JOIN users u ON u.id = b.user_id "
                "JOIN events e ON e.id = b.event_id ORDER BY u.email, e.code, b.created_at"
            )
        ).all()
    return [("users", *users), ("events", *events), ("bookings", *bookings)]


def _unbalanced(engine: Engine) -> list[str]:
    """Codes of events where total_seats != seats_available + confirmed tickets."""
    with engine.connect() as connection:
        return list(
            connection.execute(
                text(
                    "SELECT e.code FROM events e LEFT JOIN bookings b "
                    "ON b.event_id = e.id AND b.status = 'confirmed' "
                    "GROUP BY e.id HAVING e.total_seats <> e.seats_available "
                    "+ COALESCE(SUM(b.tickets), 0)"
                )
            ).scalars()
        )


# --- what the demo contains -------------------------------------------------------------


def test_the_demo_has_accounts_events_and_a_booking_history(clean_db: Engine) -> None:
    report = _seed(clean_db)

    with clean_db.connect() as connection:
        events = connection.execute(
            text("SELECT code, category, starts_at, ticket_price, seats_available FROM events")
        ).all()
        roles: dict[str, str] = dict(
            connection.execute(text("SELECT email, role FROM users")).all()
        )
        evaluator_bookings = connection.execute(
            text(
                "SELECT b.status, e.starts_at FROM bookings b "
                "JOIN users u ON u.id = b.user_id JOIN events e ON e.id = b.event_id "
                "WHERE u.email = :email"
            ),
            {"email": DEMO_EVALUATOR.email},
        ).all()

    assert report.events == len(events) >= 15
    assert all(code.startswith(DEMO_EVENT_CODE_PREFIX) for code, *_ in events)
    assert all(is_demo_email(email) for email in roles)
    assert roles[DEMO_EVALUATOR.email] == "customer"
    assert roles[DEMO_ADMIN.email] == "admin"
    assert {category for _, category, *_ in events} == {
        "concert",
        "conference",
        "sports",
        "theatre",
        "comedy",
        "workshop",
    }
    upcoming = [e for e in events if e.starts_at > NOW]
    assert any(e.seats_available == 0 for e in upcoming), "a sold-out event"
    assert any(e.seats_available == 2 for e in upcoming), "an event with two seats left"
    assert any(e.ticket_price == 0 for e in upcoming), "a free event"
    assert any(e.starts_at - NOW <= timedelta(hours=1) for e in upcoming), "one starting soon"
    assert len([e for e in events if e.starts_at <= NOW]) >= 2, "past events"
    tabs = Counter(
        "cancelled" if status == "cancelled" else ("upcoming" if starts > NOW else "past")
        for status, starts in evaluator_bookings
    )
    assert tabs["upcoming"] >= 2 and tabs["past"] >= 2 and tabs["cancelled"] >= 1


def test_the_demo_credentials_work_through_the_real_login(
    clean_db: Engine, client: TestClient
) -> None:
    _seed(clean_db)

    for account, role in [(DEMO_EVALUATOR, "customer"), (DEMO_ADMIN, "admin")]:
        response = client.post(
            "/api/auth/login", json={"email": account.email, "password": account.password}
        )
        assert response.status_code == 200, account.email
        assert response.json()["user"]["role"] == role


def test_every_event_balances_after_seeding(clean_db: Engine) -> None:
    _seed(clean_db)

    assert _unbalanced(clean_db) == []


# --- repeatable, and scoped to demo-owned data -------------------------------------------


def test_running_it_twice_gives_the_same_demo(clean_db: Engine) -> None:
    _seed(clean_db)
    first = _logical(clean_db)

    _seed(clean_db)

    assert _logical(clean_db) == first


def test_real_users_events_and_bookings_are_untouched(
    clean_db: Engine, client: TestClient, admin_headers: dict[str, str]
) -> None:
    real_event = create_event(client, admin_headers, code="REAL-GIG", seats_available=50)
    customer = bearer(register(client, email="real.customer@example.com")["access_token"])
    client.post(f"/api/events/{real_event['id']}/book", json={"tickets": 3}, headers=customer)
    before = _dump(clean_db)

    _seed(clean_db)
    _seed(clean_db)

    after = _dump(clean_db)
    for table in before:
        assert set(before[table]) <= set(after[table]), f"a real row in {table} changed"


def test_a_demo_users_booking_on_a_real_event_is_removed_and_its_seats_returned(
    clean_db: Engine, client: TestClient, admin_headers: dict[str, str]
) -> None:
    # The booking belongs to a demo user, so it is demo-owned; the event is real. Removing
    # the booking must give its seats back, or the real event would stop balancing.
    real_event = create_event(client, admin_headers, code="REAL-GIG", seats_available=50)
    _seed(clean_db)
    evaluator = client.post(
        "/api/auth/login",
        json={"email": DEMO_EVALUATOR.email, "password": DEMO_EVALUATOR.password},
    ).json()["access_token"]
    client.post(
        f"/api/events/{real_event['id']}/book", json={"tickets": 4}, headers=bearer(evaluator)
    )

    _seed(clean_db)

    with clean_db.connect() as connection:
        seats = connection.execute(
            text("SELECT seats_available FROM events WHERE code = 'REAL-GIG'")
        ).scalar_one()
        on_real = connection.execute(
            text(
                "SELECT count(*) FROM bookings b JOIN events e ON e.id = b.event_id "
                "WHERE e.code = 'REAL-GIG'"
            )
        ).scalar_one()
    assert (seats, on_real) == (50, 0)
    assert _unbalanced(clean_db) == []


# --- refusing safely -----------------------------------------------------------------------


@pytest.fixture
def real_booking_on_a_demo_event(clean_db: Engine, client: TestClient) -> str:
    """A real customer books a seeded demo event; returns the event's code."""
    _seed(clean_db)
    customer = bearer(
        register(client, email="real.fan@example.com", full_name="Priya Sharma")["access_token"]
    )
    events = client.get("/api/events", headers=customer).json()["items"]
    target = next(e for e in events if e["is_bookable"] and e["seats_available"] >= 1)
    booked = client.post(f"/api/events/{target['id']}/book", json={"tickets": 1}, headers=customer)
    assert booked.status_code == 201
    return str(target["code"])


def test_a_real_booking_on_a_demo_event_aborts_and_changes_nothing(
    clean_db: Engine, real_booking_on_a_demo_event: str
) -> None:
    before = _dump(clean_db)

    with pytest.raises(DemoResetBlockedError) as blocked:
        _seed(clean_db)

    assert _dump(clean_db) == before  # every table, byte for byte
    message = str(blocked.value)
    assert real_booking_on_a_demo_event in message
    with clean_db.connect() as connection:
        name = connection.execute(
            text("SELECT name FROM events WHERE code = :code"),
            {"code": real_booking_on_a_demo_event},
        ).scalar_one()
    assert name in message
    # Identifies the event, never the customer.
    assert "real.fan@example.com" not in message
    assert "Priya" not in message


def test_a_failure_after_the_deletions_rolls_everything_back(
    clean_db: Engine,
    client: TestClient,
    admin_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    create_event(client, admin_headers, code="REAL-GIG", seats_available=50)
    _seed(clean_db)
    before = _dump(clean_db)

    def fail(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("simulated failure while rebuilding the demo")

    # Called after the old demo data has been deleted and the new data written.
    monkeypatch.setattr(demo_service, "_verify_seat_balance", fail)

    with pytest.raises(RuntimeError, match="simulated failure"):
        _seed(clean_db)

    assert _dump(clean_db) == before


# --- the command -------------------------------------------------------------------------


def test_the_command_seeds_and_prints_the_credentials(
    settings: Settings, clean_db: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["seed-demo"], settings=settings) == 0

    output = capsys.readouterr().out
    assert DEMO_EVALUATOR.email in output and DEMO_ADMIN.email in output
    with clean_db.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM events")).scalar_one() > 0


def test_the_command_reports_a_blocked_reset_without_a_traceback(
    settings: Settings,
    real_booking_on_a_demo_event: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["seed-demo"], settings=settings) == 1

    error = capsys.readouterr().err
    assert real_booking_on_a_demo_event in error
    assert "Traceback" not in error


@pytest.fixture
def production(settings: Settings) -> Settings:
    # model_copy does not validate, so the secret must already be a SecretStr, as validation
    # would have made it.
    return settings.model_copy(
        update={"environment": "production", "jwt_secret": SecretStr("x" * 48)}
    )


def test_the_command_refuses_to_run_in_production(
    production: Settings, clean_db: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    before = _dump(clean_db)

    assert cli.main(["seed-demo"], settings=production) == 1

    assert "production" in capsys.readouterr().err
    assert _dump(clean_db) == before


def test_production_can_be_seeded_only_when_explicitly_allowed(
    production: Settings, clean_db: Engine
) -> None:
    # For a deliberately public demo deployment.
    assert cli.main(["seed-demo", "--allow-production"], settings=production) == 0
