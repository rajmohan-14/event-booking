"""Database-level guarantees for bookings (docs/database.md, ADR-008, ADR-022).

Raw SQL on purpose: the database itself must refuse a booking whose numbers or status do
not add up, whatever the application code does.
"""

import uuid
from typing import Any

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError


@pytest.fixture
def owner_and_event(clean_db: Engine) -> tuple[uuid.UUID, uuid.UUID]:
    user_id, event_id = uuid.uuid4(), uuid.uuid4()
    with clean_db.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users (id, email, full_name, password_hash) "
                "VALUES (:id, 'raj@example.com', 'Raj', 'not-a-real-hash')"
            ),
            {"id": user_id},
        )
        connection.execute(
            text(
                "INSERT INTO events (id, code, name, venue, category, starts_at, ticket_price, "
                "total_seats, seats_available) VALUES (:id, 'ROCK-2027', 'Rock Night', 'NSCI', "
                "'concert', '2027-02-01T19:30:00+05:30', 19.99, 100, 100)"
            ),
            {"id": event_id},
        )
    return user_id, event_id


def _insert_booking(
    engine: Engine, owner_and_event: tuple[uuid.UUID, uuid.UUID], **overrides: Any
) -> uuid.UUID:
    user_id, event_id = owner_and_event
    booking_id = uuid.uuid4()
    values: dict[str, Any] = {
        "user_id": user_id,
        "event_id": event_id,
        "tickets": 3,
        "unit_price": "19.99",
        "total_price": "59.97",
        "status": "confirmed",
        **overrides,
        "id": booking_id,  # last, as in the events helper: the id returned is the id inserted
    }
    columns = ", ".join(values)
    params = ", ".join(f":{name}" for name in values)
    with engine.begin() as connection:
        connection.execute(text(f"INSERT INTO bookings ({columns}) VALUES ({params})"), values)
    return booking_id


def test_a_valid_booking_is_stored_with_its_creation_time(
    clean_db: Engine, owner_and_event: tuple[uuid.UUID, uuid.UUID]
) -> None:
    booking_id = _insert_booking(clean_db, owner_and_event)

    with clean_db.connect() as connection:
        created_at, total = connection.execute(
            text("SELECT created_at, total_price FROM bookings WHERE id = :id"),
            {"id": booking_id},
        ).one()

    assert created_at is not None
    assert str(total) == "59.97"  # 3 x 19.99, exactly


def test_at_least_one_ticket(
    clean_db: Engine, owner_and_event: tuple[uuid.UUID, uuid.UUID]
) -> None:
    with pytest.raises(IntegrityError, match="ck_bookings_tickets_positive"):
        _insert_booking(clean_db, owner_and_event, tickets=0, total_price="0.00")


def test_total_must_equal_unit_price_times_tickets(
    clean_db: Engine, owner_and_event: tuple[uuid.UUID, uuid.UUID]
) -> None:
    with pytest.raises(IntegrityError, match="ck_bookings_total_matches"):
        _insert_booking(clean_db, owner_and_event, total_price="59.96")


def test_status_must_be_confirmed_or_cancelled(
    clean_db: Engine, owner_and_event: tuple[uuid.UUID, uuid.UUID]
) -> None:
    with pytest.raises(IntegrityError, match="ck_bookings_status_allowed"):
        _insert_booking(clean_db, owner_and_event, status="pending")


@pytest.mark.parametrize(
    "overrides",
    [
        {"status": "cancelled"},  # cancelled without a time
        {"status": "confirmed", "cancelled_at": "2027-01-02T10:00:00+00:00"},
    ],
    ids=["cancelled without time", "confirmed with time"],
)
def test_cancellation_time_is_set_exactly_when_cancelled(
    clean_db: Engine, owner_and_event: tuple[uuid.UUID, uuid.UUID], overrides: dict[str, str]
) -> None:
    with pytest.raises(IntegrityError, match="ck_bookings_cancelled_at_matches_status"):
        _insert_booking(clean_db, owner_and_event, **overrides)


def test_idempotency_key_is_unique_per_user(
    clean_db: Engine, owner_and_event: tuple[uuid.UUID, uuid.UUID]
) -> None:
    _insert_booking(clean_db, owner_and_event, idempotency_key="retry-1")

    with pytest.raises(IntegrityError, match="uq_bookings_user_id_idempotency_key"):
        _insert_booking(clean_db, owner_and_event, idempotency_key="retry-1")


def test_bookings_without_a_key_never_conflict(
    clean_db: Engine, owner_and_event: tuple[uuid.UUID, uuid.UUID]
) -> None:
    # NULLs are distinct in a PostgreSQL unique constraint.
    _insert_booking(clean_db, owner_and_event)
    _insert_booking(clean_db, owner_and_event)


def test_a_booked_event_cannot_be_hard_deleted(
    clean_db: Engine, owner_and_event: tuple[uuid.UUID, uuid.UUID]
) -> None:
    # Bookings must outlive any attempt to remove their event (ADR-014).
    _insert_booking(clean_db, owner_and_event)

    with (
        pytest.raises(IntegrityError, match="fk_bookings_event_id_events"),
        clean_db.begin() as connection,
    ):
        connection.execute(text("DELETE FROM events"))
