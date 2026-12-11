"""Many admins adding seats to one event at the same moment.

A read-then-write implementation ("read 500, add 5, write 505") loses updates when two
requests read the same value. Every addition must count.
"""

import threading
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.core.clock import FixedClock
from app.models import Event
from app.services.event_service import EventService

pytestmark = pytest.mark.concurrency

NOW = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)
ADMINS = 20
SEATS_EACH = 5
INITIAL_SEATS = 500


def _seed_event(engine: Engine) -> uuid.UUID:
    with Session(engine) as session:
        event = Event(
            code="ROCK-2027",
            name="Rock Night",
            venue="NSCI Dome, Mumbai",
            category="concert",
            starts_at=NOW + timedelta(days=30),
            ticket_price=Decimal("1499.00"),
            total_seats=INITIAL_SEATS,
            seats_available=INITIAL_SEATS,
        )
        session.add(event)
        session.commit()
        return event.id


def test_simultaneous_additions_are_never_lost(clean_db: Engine) -> None:
    event_id = _seed_event(clean_db)
    start = threading.Barrier(ADMINS)
    errors: list[BaseException] = []

    def add() -> None:
        try:
            with Session(clean_db) as session:
                service = EventService(session, FixedClock(NOW))
                start.wait()  # release every thread at once
                service.add_seats(event_id, SEATS_EACH)
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=add) for _ in range(ADMINS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    with Session(clean_db) as session:
        event = session.get(Event, event_id)
        assert event is not None
        assert event.total_seats == INITIAL_SEATS + ADMINS * SEATS_EACH
        assert event.seats_available == INITIAL_SEATS + ADMINS * SEATS_EACH
