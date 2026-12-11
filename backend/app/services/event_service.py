"""Event management (ADR-014, ADR-015, ADR-021)."""

from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.clock import Clock
from app.core.errors import ConflictError, UnprocessableError
from app.db.errors import violated_constraint
from app.models import Event
from app.repositories import events

UNIQUE_CODE_CONSTRAINT = "uq_events_code"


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
        self._require_future_start(details.starts_at)
        if events.get_by_code(self._session, details.code) is not None:
            raise EventCodeTakenError()

        event = Event(**asdict(details), total_seats=seats, seats_available=seats)
        self._session.add(event)
        self._commit()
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
