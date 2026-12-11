"""Database-level guarantees for events (docs/database.md, ADR-021).

Raw SQL on purpose: each test tries to store something impossible and expects the database
itself to refuse, whatever the application code does.
"""

import uuid
from typing import Any

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import DataError, IntegrityError

VALID: dict[str, Any] = {
    "code": "ROCK-2027",
    "name": "Rock Night",
    "venue": "NSCI Dome, Mumbai",
    "category": "concert",
    "starts_at": "2027-01-15T19:30:00+05:30",
    "ticket_price": "1499.00",
    "total_seats": 500,
    "seats_available": 500,
}


def _insert_event(engine: Engine, **overrides: Any) -> uuid.UUID:
    event_id = uuid.uuid4()
    values = {**VALID, **overrides, "id": event_id}
    columns = ", ".join(values)
    params = ", ".join(f":{name}" for name in values)
    with engine.begin() as connection:
        connection.execute(text(f"INSERT INTO events ({columns}) VALUES ({params})"), values)
    return event_id


def test_a_valid_event_is_stored_with_timestamps(clean_db: Engine) -> None:
    event_id = _insert_event(clean_db)

    with clean_db.connect() as connection:
        row = connection.execute(
            text("SELECT created_at, updated_at, deleted_at FROM events WHERE id = :id"),
            {"id": event_id},
        ).one()

    assert row.created_at is not None
    assert row.updated_at is not None
    assert row.deleted_at is None


def test_code_is_unique(clean_db: Engine) -> None:
    _insert_event(clean_db)

    with pytest.raises(IntegrityError, match="uq_events_code"):
        _insert_event(clean_db)


@pytest.mark.parametrize("code", ["rock-2027", "AB", "ROCK 2027", "ROCK_2027"])
def test_code_must_match_the_format(clean_db: Engine, code: str) -> None:
    with pytest.raises(IntegrityError, match="ck_events_code_format"):
        _insert_event(clean_db, code=code)


def test_code_longer_than_32_characters_is_rejected(clean_db: Engine) -> None:
    # Refused by the VARCHAR(32) column type itself, before the format check runs.
    with pytest.raises(DataError, match="too long"):
        _insert_event(clean_db, code="R" * 33)


def test_category_must_be_known(clean_db: Engine) -> None:
    with pytest.raises(IntegrityError, match="ck_events_category_allowed"):
        _insert_event(clean_db, category="cooking")


def test_price_cannot_be_negative(clean_db: Engine) -> None:
    with pytest.raises(IntegrityError, match="ck_events_ticket_price_non_negative"):
        _insert_event(clean_db, ticket_price="-1.00")


def test_free_events_are_allowed(clean_db: Engine) -> None:
    _insert_event(clean_db, ticket_price="0.00")


def test_seats_available_cannot_go_negative(clean_db: Engine) -> None:
    # The last line of defence against overselling (ADR-005).
    with pytest.raises(IntegrityError, match="ck_events_seats_available_non_negative"):
        _insert_event(clean_db, seats_available=-1)


def test_seats_available_cannot_exceed_total_seats(clean_db: Engine) -> None:
    with pytest.raises(IntegrityError, match="ck_events_seats_within_total"):
        _insert_event(clean_db, total_seats=100, seats_available=101)


def test_price_is_stored_exactly(clean_db: Engine) -> None:
    event_id = _insert_event(clean_db, ticket_price="19.99")

    with clean_db.connect() as connection:
        price = connection.execute(
            text("SELECT ticket_price FROM events WHERE id = :id"), {"id": event_id}
        ).scalar_one()

    assert str(price) == "19.99"  # NUMERIC, not a binary float
