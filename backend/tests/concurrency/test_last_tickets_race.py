"""100 users try to book the last 5 tickets at the same instant (ADR-005).

Each user runs in its own thread with its own database connection, and a barrier releases
all of them together, so their transactions genuinely overlap in PostgreSQL. Whatever the
interleaving, the system must never sell more seats than exist.
"""

import threading
import uuid
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import Engine, create_engine, func, select, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.core.clock import FixedClock
from app.core.errors import AppError
from app.models import Booking, BookingStatus, Event, User
from app.services.booking_service import BookingService

pytestmark = pytest.mark.concurrency

NOW = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)
USERS = 100
LAST_SEATS = 5


@pytest.fixture
def engine(clean_db: Engine) -> Iterator[Engine]:
    """One real connection per thread (no pool to queue behind), so all 100 run at once."""
    engine = create_engine(clean_db.url, poolclass=NullPool)
    yield engine
    engine.dispose()


def _seed(engine: Engine) -> tuple[uuid.UUID, list[uuid.UUID]]:
    user_ids = [uuid.uuid4() for _ in range(USERS)]
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users (id, email, full_name, password_hash) "
                "VALUES (:id, :email, 'Fan', 'not-a-real-hash')"
            ),
            [{"id": user_id, "email": f"fan{i}@example.com"} for i, user_id in enumerate(user_ids)],
        )
    with Session(engine) as session:
        event = Event(
            code="FINAL-SHOW",
            name="The Final Show",
            venue="NSCI Dome, Mumbai",
            category="concert",
            starts_at=NOW + timedelta(days=30),
            ticket_price=Decimal("1499.00"),
            total_seats=LAST_SEATS,
            seats_available=LAST_SEATS,
        )
        session.add(event)
        session.commit()
        return event.id, user_ids


def _race(
    engine: Engine, event_id: uuid.UUID, user_ids: list[uuid.UUID], tickets: int
) -> Counter[str]:
    """Every user tries to book ``tickets`` tickets at once; returns outcome counts."""
    start = threading.Barrier(len(user_ids))
    outcomes: Counter[str] = Counter()
    lock = threading.Lock()

    def attempt(user_id: uuid.UUID) -> None:
        with Session(engine) as session:
            user = session.get(User, user_id)
            assert user is not None
            service = BookingService(session, FixedClock(NOW))
            start.wait()  # release all users together
            try:
                service.book(user, event_id, tickets)
                outcome = "booked"
            except AppError as exc:
                outcome = exc.code
            except Exception as exc:  # anything else is a bug; surface it in the assertion
                outcome = f"unexpected {type(exc).__name__}"
        with lock:
            outcomes[outcome] += 1

    threads = [threading.Thread(target=attempt, args=(user_id,)) for user_id in user_ids]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return outcomes


def _sold_and_left(engine: Engine, event_id: uuid.UUID) -> tuple[int, int, int]:
    with Session(engine) as session:
        sold = session.scalar(
            select(func.coalesce(func.sum(Booking.tickets), 0)).where(
                Booking.event_id == event_id, Booking.status == BookingStatus.CONFIRMED.value
            )
        )
        bookings = session.scalar(
            select(func.count()).select_from(Booking).where(Booking.event_id == event_id)
        )
        event = session.get(Event, event_id)
        assert event is not None
        return int(sold or 0), int(bookings or 0), event.seats_available


@pytest.mark.parametrize("attempt", range(3))
def test_100_users_racing_for_the_last_5_tickets_never_oversell(
    engine: Engine, attempt: int
) -> None:
    event_id, user_ids = _seed(engine)

    outcomes = _race(engine, event_id, user_ids, tickets=1)

    sold, bookings, left = _sold_and_left(engine, event_id)
    assert outcomes == Counter({"booked": 5, "EVENT_SOLD_OUT": 95})
    assert (sold, bookings, left) == (5, 5, 0)


def test_requests_that_no_longer_fit_are_refused(engine: Engine) -> None:
    # Everyone wants 2 of the 5 seats: two bookings fit, then 1 seat is left, which is too
    # few for anyone else. Nobody may get a partial booking or push the count below zero.
    event_id, user_ids = _seed(engine)

    outcomes = _race(engine, event_id, user_ids, tickets=2)

    sold, bookings, left = _sold_and_left(engine, event_id)
    assert outcomes == Counter({"booked": 2, "INSUFFICIENT_SEATS": 98})
    assert (sold, bookings, left) == (4, 2, 1)
