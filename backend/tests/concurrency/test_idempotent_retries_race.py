"""One user's retries with the same Idempotency-Key arriving at the same instant.

E.g. a client that times out and retries aggressively. However the requests interleave,
there must be exactly one booking, and every request must get that booking back.
"""

import threading
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import Engine, create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.core.clock import FixedClock
from app.models import Booking, Event, User
from app.services.booking_service import BookingService

pytestmark = pytest.mark.concurrency

NOW = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)
RETRIES = 20


@pytest.fixture
def engine(clean_db: Engine) -> Iterator[Engine]:
    engine = create_engine(clean_db.url, poolclass=NullPool)
    yield engine
    engine.dispose()


def test_simultaneous_retries_create_one_booking(engine: Engine) -> None:
    with Session(engine) as session:
        user = User(email="raj@example.com", full_name="Raj", password_hash="not-a-real-hash")
        event = Event(
            code="ROCK-2027",
            name="Rock Night",
            venue="NSCI Dome, Mumbai",
            category="concert",
            starts_at=NOW + timedelta(days=30),
            ticket_price=Decimal("1499.00"),
            total_seats=100,
            seats_available=100,
        )
        session.add_all([user, event])
        session.commit()
        user_id, event_id = user.id, event.id

    start = threading.Barrier(RETRIES)
    booking_ids: list[uuid.UUID] = []
    errors: list[BaseException] = []
    lock = threading.Lock()

    def retry() -> None:
        try:
            with Session(engine) as session:
                me = session.get(User, user_id)
                assert me is not None
                service = BookingService(session, FixedClock(NOW))
                start.wait()
                result = service.book(me, event_id, 2, idempotency_key="checkout-7f3a")
                with lock:
                    booking_ids.append(result.booking.id)
        except BaseException as exc:
            with lock:
                errors.append(exc)

    threads = [threading.Thread(target=retry) for _ in range(RETRIES)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert len(booking_ids) == RETRIES
    assert len(set(booking_ids)) == 1  # everyone got the same booking
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(Booking)) == 1
        stored = session.get(Event, event_id)
        assert stored is not None
        assert stored.seats_available == 98  # taken once
