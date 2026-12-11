"""Booking tickets (ADR-005, ADR-008, ADR-022)."""

import uuid

from sqlalchemy.orm import Session

from app.core.clock import Clock
from app.core.errors import ConflictError
from app.models import Booking, BookingStatus, User
from app.repositories import events
from app.services.event_service import EventAlreadyStartedError, EventNotFoundError


class EventSoldOutError(ConflictError):
    code = "EVENT_SOLD_OUT"

    def __init__(self) -> None:
        super().__init__("This event is sold out.")


class InsufficientSeatsError(ConflictError):
    code = "INSUFFICIENT_SEATS"

    def __init__(self, available: int) -> None:
        seats = "1 seat is" if available == 1 else f"{available} seats are"
        super().__init__(f"Only {seats} available for this event.")


class BookingService:
    def __init__(self, session: Session, clock: Clock) -> None:
        self._session = session
        self._clock = clock

    def book(self, user: User, event_id: uuid.UUID, tickets: int) -> Booking:
        """Book ``tickets`` seats for ``user``, at the event's current price.

        Refusals (not found, started, sold out, too few seats) change nothing.

        Concurrency (ADR-005): the event row is locked (SELECT ... FOR UPDATE) before the
        seat count is read. A second booker for the same event waits at that line until the
        first commits, then reads the updated count, so check-then-decrement is atomic and
        seats can never be oversold. Bookings for other events are not blocked. The
        decrement and the booking insert are one transaction: both happen or neither does.
        """
        event = events.get_active(self._session, event_id, for_update=True)
        if event is None:
            raise EventNotFoundError()
        now = self._clock.now()
        if event.has_started(now):
            raise EventAlreadyStartedError()
        if event.seats_available == 0:
            raise EventSoldOutError()
        if tickets > event.seats_available:
            raise InsufficientSeatsError(event.seats_available)

        event.seats_available -= tickets
        booking = Booking(
            user_id=user.id,
            event_id=event.id,
            tickets=tickets,
            unit_price=event.ticket_price,
            total_price=event.ticket_price * tickets,
            status=BookingStatus.CONFIRMED.value,
            # From the injected clock, like every other time in the system (ADR-009).
            created_at=now,
        )
        booking.event = event
        self._session.add(booking)
        self._session.commit()
        return booking
