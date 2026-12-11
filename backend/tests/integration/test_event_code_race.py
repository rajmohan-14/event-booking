"""Two admins creating events with the same code at the same moment.

Both can pass the "is this code taken?" check before either inserts; the UNIQUE constraint
must decide, and the loser must get the normal EVENT_CODE_TAKEN conflict, not a 500.
"""

import threading
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.core.clock import FixedClock
from app.models import Event
from app.services.event_service import EventCodeTakenError, EventDetails, EventService

ATTEMPTS = 8
NOW = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)


def test_simultaneous_creations_with_one_code_create_exactly_one_event(clean_db: Engine) -> None:
    details = EventDetails(
        code="ROCK-2027",
        name="Rock Night",
        venue="NSCI Dome, Mumbai",
        category="concert",
        description=None,
        starts_at=NOW + timedelta(days=30),
        ticket_price=Decimal("1499.00"),
    )
    start = threading.Barrier(ATTEMPTS)
    outcomes: list[str] = []
    lock = threading.Lock()

    def create() -> None:
        with Session(clean_db) as session:
            service = EventService(session, FixedClock(NOW))
            start.wait()
            try:
                service.create(details, seats=100)
                outcome = "created"
            except EventCodeTakenError:
                outcome = "conflict"
            except Exception as exc:
                outcome = f"unexpected {type(exc).__name__}"
        with lock:
            outcomes.append(outcome)

    threads = [threading.Thread(target=create) for _ in range(ATTEMPTS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(outcomes) == ["conflict"] * (ATTEMPTS - 1) + ["created"]
    with Session(clean_db) as session:
        assert session.scalar(select(func.count()).select_from(Event)) == 1
