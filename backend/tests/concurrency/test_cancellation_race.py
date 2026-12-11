"""Cancellations racing each other and racing new bookings (ADR-006).

- Ten simultaneous cancels of one booking: exactly one succeeds and the seats come back
  exactly once.
- Bookings and cancellations hitting one event together: every flow locks the event first,
  then the booking, so nothing deadlocks and the seat count always balances:
  total_seats == seats_available + tickets in confirmed bookings.
"""

import threading
import uuid
from collections import Counter
from collections.abc import Callable, Iterator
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


@pytest.fixture
def engine(clean_db: Engine) -> Iterator[Engine]:
    engine = create_engine(clean_db.url, poolclass=NullPool)
    yield engine
    engine.dispose()


def _seed(engine: Engine, users: int, seats: int) -> tuple[uuid.UUID, list[uuid.UUID]]:
    user_ids = [uuid.uuid4() for _ in range(users)]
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
            code="ROCK-2027",
            name="Rock Night",
            venue="NSCI Dome, Mumbai",
            category="concert",
            starts_at=NOW + timedelta(days=30),
            ticket_price=Decimal("1499.00"),
            total_seats=seats,
            seats_available=seats,
        )
        session.add(event)
        session.commit()
        return event.id, user_ids


def _run_together(
    actions: list[Callable[[BookingService, Session], None]], engine: Engine
) -> Counter[str]:
    start = threading.Barrier(len(actions))
    outcomes: Counter[str] = Counter()
    lock = threading.Lock()

    def run(action: Callable[[BookingService, Session], None]) -> None:
        with Session(engine) as session:
            service = BookingService(session, FixedClock(NOW))
            start.wait()
            try:
                action(service, session)
                outcome = "ok"
            except AppError as exc:
                outcome = exc.code
            except Exception as exc:  # deadlocks would surface here
                outcome = f"unexpected {type(exc).__name__}"
        with lock:
            outcomes[outcome] += 1

    threads = [threading.Thread(target=run, args=(action,)) for action in actions]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert not any(thread.is_alive() for thread in threads), "threads hung: possible deadlock"
    return outcomes


def _balance(engine: Engine, event_id: uuid.UUID) -> tuple[int, int, int]:
    with Session(engine) as session:
        event = session.get(Event, event_id)
        assert event is not None
        sold = session.scalar(
            select(func.coalesce(func.sum(Booking.tickets), 0)).where(
                Booking.event_id == event_id, Booking.status == BookingStatus.CONFIRMED.value
            )
        )
        return event.total_seats, event.seats_available, int(sold or 0)


def test_simultaneous_cancels_of_one_booking_return_the_seats_once(engine: Engine) -> None:
    event_id, [owner_id] = _seed(engine, users=1, seats=10)
    with Session(engine) as session:
        owner = session.get(User, owner_id)
        assert owner is not None
        booking_id = BookingService(session, FixedClock(NOW)).book(owner, event_id, 3).booking.id

    def cancel(service: BookingService, session: Session) -> None:
        me = session.get(User, owner_id)
        assert me is not None
        service.cancel(me, booking_id)

    outcomes = _run_together([cancel] * 10, engine)

    assert outcomes == Counter({"ok": 1, "BOOKING_ALREADY_CANCELLED": 9})
    assert _balance(engine, event_id) == (10, 10, 0)


def test_bookings_and_cancellations_together_keep_the_seats_balanced(engine: Engine) -> None:
    # 30 users hold 1-ticket bookings; at the same instant those 30 cancel while 30 others
    # try to book. However it interleaves: no deadlock, and the books always balance.
    event_id, user_ids = _seed(engine, users=60, seats=40)
    holders, newcomers = user_ids[:30], user_ids[30:]
    held: dict[uuid.UUID, uuid.UUID] = {}
    with Session(engine) as session:
        service = BookingService(session, FixedClock(NOW))
        for user_id in holders:
            user = session.get(User, user_id)
            assert user is not None
            held[user_id] = service.book(user, event_id, 1).booking.id

    def canceller(user_id: uuid.UUID) -> Callable[[BookingService, Session], None]:
        def cancel(service: BookingService, session: Session) -> None:
            user = session.get(User, user_id)
            assert user is not None
            service.cancel(user, held[user_id])

        return cancel

    def booker(user_id: uuid.UUID) -> Callable[[BookingService, Session], None]:
        def book(service: BookingService, session: Session) -> None:
            user = session.get(User, user_id)
            assert user is not None
            service.book(user, event_id, 1)

        return book

    actions = [canceller(u) for u in holders] + [booker(u) for u in newcomers]
    outcomes = _run_together(actions, engine)

    assert not [outcome for outcome in outcomes if outcome.startswith("unexpected")]
    total, available, sold = _balance(engine, event_id)
    assert total == available + sold == 40
    # 40 seats, 30 cancelled, at most 30 newcomers: everyone fits, whatever the order.
    assert outcomes == Counter({"ok": 60})
    assert sold == 30
