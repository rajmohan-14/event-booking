"""Booking tickets (ADR-005, ADR-008, ADR-022)."""

import uuid
from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.clock import Clock
from app.core.errors import ConflictError, ForbiddenError, NotFoundError, UnprocessableError
from app.db.errors import violated_constraint
from app.models import Booking, BookingStatus, User
from app.repositories import bookings, events
from app.repositories.bookings import BookingView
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


class BookingNotFoundError(NotFoundError):
    code = "BOOKING_NOT_FOUND"

    def __init__(self) -> None:
        super().__init__("No such booking.")


class NotBookingOwnerError(ForbiddenError):
    code = "NOT_BOOKING_OWNER"

    def __init__(self) -> None:
        super().__init__("Only the person who made this booking can cancel it.")


class BookingAlreadyCancelledError(ConflictError):
    code = "BOOKING_ALREADY_CANCELLED"

    def __init__(self) -> None:
        super().__init__("This booking has already been cancelled.")


class IdempotencyKeyReusedError(UnprocessableError):
    code = "IDEMPOTENCY_KEY_REUSED"

    def __init__(self) -> None:
        super().__init__("This Idempotency-Key was already used for a different booking request.")


UNIQUE_KEY_CONSTRAINT = "uq_bookings_user_id_idempotency_key"


@dataclass(frozen=True)
class BookingResult:
    booking: Booking
    replayed: bool  # True when an earlier request with the same key created it


class BookingService:
    def __init__(self, session: Session, clock: Clock) -> None:
        self._session = session
        self._clock = clock

    def book(
        self,
        user: User,
        event_id: uuid.UUID,
        tickets: int,
        idempotency_key: str | None = None,
    ) -> BookingResult:
        """Book ``tickets`` seats for ``user``, at the event's current price.

        Refusals (not found, started, sold out, too few seats) change nothing.

        Concurrency (ADR-005): the event row is locked (SELECT ... FOR UPDATE) before the
        seat count is read. A second booker for the same event waits at that line until the
        first commits, then reads the updated count, so check-then-decrement is atomic and
        seats can never be oversold. Bookings for other events are not blocked. The
        decrement and the booking insert are one transaction: both happen or neither does.

        Idempotency (ADR-007): with a key, a request that repeats an earlier one returns
        that booking instead of creating another, even if the event has since sold out or
        started. The key is checked before the lock (fast path), again after it (repeats
        for the same event queue on the lock), and finally by the UNIQUE constraint.
        """
        if idempotency_key is not None:
            earlier = self._earlier_booking(user, idempotency_key, event_id, tickets)
            if earlier is not None:
                return BookingResult(earlier, replayed=True)

        event = events.get_active(self._session, event_id, for_update=True)
        if event is None:
            raise EventNotFoundError()
        if idempotency_key is not None:
            earlier = self._earlier_booking(user, idempotency_key, event_id, tickets)
            if earlier is not None:
                self._session.rollback()  # release the lock; nothing was changed
                return BookingResult(earlier, replayed=True)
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
            idempotency_key=idempotency_key,
            # From the injected clock, like every other time in the system (ADR-009).
            created_at=now,
        )
        booking.event = event
        self._session.add(booking)
        try:
            self._session.commit()
        except IntegrityError as exc:
            # Only reachable when the same key raced in for a *different* event (different
            # lock): the constraint picked a winner; answer as a retry would be answered.
            self._session.rollback()
            if idempotency_key is None or violated_constraint(exc) != UNIQUE_KEY_CONSTRAINT:
                raise
            earlier = self._earlier_booking(user, idempotency_key, event_id, tickets)
            if earlier is None:
                raise
            return BookingResult(earlier, replayed=True)
        return BookingResult(booking, replayed=False)

    def cancel(self, user: User, booking_id: uuid.UUID) -> Booking:
        """Cancel the user's own booking before the event starts, returning its seats.

        Concurrency (ADR-006): ownership is checked on an unlocked read (it never changes);
        then the event row is locked, then the booking row - the same order as every other
        flow that locks both, so bookings and cancellations cannot deadlock. Status and start
        time are re-checked under the locks, so of several simultaneous cancels exactly one
        succeeds and the seats come back exactly once.
        """
        booking = self._owned_booking(user, booking_id)
        event = events.get_any(self._session, booking.event_id, for_update=True)
        locked = bookings.get(self._session, booking_id, for_update=True)
        assert event is not None and locked is not None  # rows are never hard-deleted
        if locked.is_cancelled:
            raise BookingAlreadyCancelledError()
        now = self._clock.now()
        if event.has_started(now):
            raise EventAlreadyStartedError()

        locked.status = BookingStatus.CANCELLED.value
        locked.cancelled_at = now
        event.seats_available += locked.tickets
        self._session.commit()
        return locked

    def get_mine(self, user: User, booking_id: uuid.UUID) -> Booking:
        """One of the user's own bookings (404 if unknown, 403 if someone else's)."""
        return self._owned_booking(user, booking_id)

    def _owned_booking(self, user: User, booking_id: uuid.UUID) -> Booking:
        """The single place that decides who may see or act on a booking.

        Ownership is checked before anything about the booking's state is used, so a
        stranger learns nothing about it beyond "not yours".
        """
        booking = bookings.get(self._session, booking_id)
        if booking is None:
            raise BookingNotFoundError()
        if booking.user_id != user.id:
            raise NotBookingOwnerError()
        return booking

    def list_mine(
        self, user: User, *, view: BookingView | None, offset: int, limit: int
    ) -> tuple[list[Booking], int]:
        """The user's bookings; "upcoming" and "past" are judged by the injected clock."""
        return bookings.list_for_user(
            self._session,
            user.id,
            view=view,
            now=self._clock.now(),
            offset=offset,
            limit=limit,
        )

    def _earlier_booking(
        self, user: User, key: str, event_id: uuid.UUID, tickets: int
    ) -> Booking | None:
        """The booking this key already produced, if the request is the same one again."""
        earlier = bookings.get_by_idempotency_key(self._session, user.id, key)
        if earlier is None:
            return None
        if earlier.event_id != event_id or earlier.tickets != tickets:
            raise IdempotencyKeyReusedError()
        return earlier
