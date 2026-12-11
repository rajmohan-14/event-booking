"""Event management (ADR-014, ADR-015, ADR-021)."""

import uuid
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.clock import Clock
from app.core.demo import DEMO_EVENT_CODE_PREFIX, is_demo_event_code
from app.core.errors import ConflictError, NotFoundError, UnprocessableError
from app.db.errors import violated_constraint
from app.models import Event
from app.repositories import events, stats
from app.repositories.events import EventFilters, EventSales, SortOrder

UNIQUE_CODE_CONSTRAINT = "uq_events_code"


class EventNotFoundError(NotFoundError):
    code = "EVENT_NOT_FOUND"

    def __init__(self) -> None:
        super().__init__("No such event.")


class EventAlreadyStartedError(ConflictError):
    code = "EVENT_ALREADY_STARTED"

    def __init__(self) -> None:
        super().__init__("This event has already started.")


class EventCodeReservedError(UnprocessableError):
    code = "EVENT_CODE_RESERVED"

    def __init__(self) -> None:
        super().__init__(
            f"Event codes starting with {DEMO_EVENT_CODE_PREFIX} are reserved for demo events, "
            f"and demo events keep a {DEMO_EVENT_CODE_PREFIX} code."
        )


class InvalidDateRangeError(UnprocessableError):
    code = "INVALID_DATE_RANGE"

    def __init__(self) -> None:
        super().__init__("date_from must not be after date_to.")


class InvalidPriceRangeError(UnprocessableError):
    code = "INVALID_PRICE_RANGE"

    def __init__(self) -> None:
        super().__init__("min_price must not be above max_price.")


class EventCodeTakenError(ConflictError):
    code = "EVENT_CODE_TAKEN"

    def __init__(self) -> None:
        super().__init__("Another event already uses this code.")


class EventStartInPastError(UnprocessableError):
    code = "EVENT_START_IN_PAST"

    def __init__(self) -> None:
        super().__init__("The event must start in the future.")


@dataclass(frozen=True)
class EventDetails:
    """The editable description of an event (everything except its seats)."""

    code: str
    name: str
    venue: str
    category: str
    description: str | None
    starts_at: datetime
    ticket_price: Decimal


class EventService:
    def __init__(self, session: Session, clock: Clock) -> None:
        self._session = session
        self._clock = clock

    def create(self, details: EventDetails, *, seats: int) -> Event:
        """Create an event with ``seats`` seats, all available."""
        details = _normalised(details)
        if is_demo_event_code(details.code):
            raise EventCodeReservedError()  # only the demo seed creates these
        self._require_future_start(details.starts_at)
        if events.get_by_code(self._session, details.code) is not None:
            raise EventCodeTakenError()

        event = Event(**asdict(details), total_seats=seats, seats_available=seats)
        self._session.add(event)
        self._commit()
        return event

    def get(self, event_id: uuid.UUID) -> Event:
        """A non-deleted event, upcoming or not."""
        event = events.get_active(self._session, event_id)
        if event is None:
            raise EventNotFoundError()
        return event

    def list_upcoming(self, *, offset: int, limit: int) -> tuple[list[Event], int]:
        """Every upcoming event, soonest first: a search with no filters."""
        return self.search(EventFilters(), sort=SortOrder.STARTS_AT, offset=offset, limit=limit)

    def search(
        self, filters: EventFilters, *, sort: SortOrder, offset: int, limit: int
    ) -> tuple[list[Event], int]:
        """Upcoming events matching every given filter."""
        if (
            filters.starts_from is not None
            and filters.starts_to is not None
            and filters.starts_from > filters.starts_to
        ):
            raise InvalidDateRangeError()
        if (
            filters.min_price is not None
            and filters.max_price is not None
            and filters.min_price > filters.max_price
        ):
            raise InvalidPriceRangeError()
        return events.search_upcoming(
            self._session,
            now=self._clock.now(),
            filters=filters,
            sort=sort,
            offset=offset,
            limit=limit,
        )

    def summary(self) -> stats.Summary:
        """For admins: totals across every event, as of the injected clock's now."""
        return stats.summary(self._session, now=self._clock.now())

    def list_with_sales(self, *, offset: int, limit: int) -> tuple[list[EventSales], int]:
        """For admins: every event, including past and deleted ones, with its sales."""
        return events.list_with_sales(self._session, offset=offset, limit=limit)

    def update(self, event_id: uuid.UUID, details: EventDetails) -> Event:
        """Replace an event's editable fields. Seats are never changed here (ADR-015)."""
        event = self._locked_upcoming_event(event_id)
        details = _normalised(details)
        if is_demo_event_code(details.code) != is_demo_event_code(event.code):
            # A code never crosses the namespace boundary (ADR-024): a real event cannot move
            # into DEMO-, and a demo event cannot leave it, or the reset would no longer see it.
            raise EventCodeReservedError()
        self._require_future_start(details.starts_at)
        other = events.get_by_code(self._session, details.code)
        if other is not None and other.id != event.id:
            raise EventCodeTakenError()

        for field, value in asdict(details).items():
            setattr(event, field, value)
        self._commit()
        return event

    def delete(self, event_id: uuid.UUID) -> None:
        """Soft-delete an event (ADR-014): hidden and unbookable, but its row, bookings and
        code are kept.
        """
        event = events.get_active(self._session, event_id, for_update=True)
        if event is None:
            raise EventNotFoundError()
        event.deleted_at = self._clock.now()
        self._session.commit()

    def add_seats(self, event_id: uuid.UUID, seats: int) -> Event:
        """Add seats to an upcoming event; all of them become available.

        The row lock makes concurrent additions queue: each one reads the total left by the
        previous one, so no addition is lost (tests/concurrency/test_add_seats_race.py).
        """
        event = self._locked_upcoming_event(event_id)
        event.total_seats += seats
        event.seats_available += seats
        self._session.commit()
        return event

    def _locked_upcoming_event(self, event_id: uuid.UUID) -> Event:
        """Lock a non-deleted event that has not started, for the rest of the transaction.

        The lock is the same one bookings take, so a change and a booking on one event
        never interleave.
        """
        event = events.get_active(self._session, event_id, for_update=True)
        if event is None:
            raise EventNotFoundError()
        if event.has_started(self._clock.now()):
            raise EventAlreadyStartedError()
        return event

    def _require_future_start(self, starts_at: datetime) -> None:
        if starts_at <= self._clock.now():
            raise EventStartInPastError()

    def _commit(self) -> None:
        """Commit, turning a lost race for an event code into the usual conflict."""
        try:
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            if violated_constraint(exc) == UNIQUE_CODE_CONSTRAINT:
                raise EventCodeTakenError() from exc
            raise


def _normalised(details: EventDetails) -> EventDetails:
    return EventDetails(**{**asdict(details), "code": details.code.strip().upper()})
