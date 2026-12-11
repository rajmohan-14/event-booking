"""Request and response bodies for bookings (docs/api-contract.md)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.models import Booking


class BookRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Strict: true, "2" and 2.5 are not ticket counts. No upper cap beyond the seats
    # available (ADR-022).
    tickets: Annotated[int, Field(ge=1, strict=True)]


class EventSummary(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    venue: str
    category: str
    starts_at: datetime


class BookingResponse(BaseModel):
    id: uuid.UUID
    event: EventSummary
    tickets: int
    unit_price: Decimal
    total_price: Decimal
    status: str
    booked_at: datetime
    cancelled_at: datetime | None
    # Computed with the server's clock, like is_bookable on events.
    can_cancel: bool

    @classmethod
    def of(cls, booking: Booking, now: datetime) -> "BookingResponse":
        event = booking.event
        return cls(
            id=booking.id,
            event=EventSummary(
                id=event.id,
                code=event.code,
                name=event.name,
                venue=event.venue,
                category=event.category,
                starts_at=event.starts_at.astimezone(UTC),
            ),
            tickets=booking.tickets,
            unit_price=booking.unit_price,
            total_price=booking.total_price,
            status=booking.status,
            booked_at=booking.created_at.astimezone(UTC),
            cancelled_at=booking.cancelled_at.astimezone(UTC) if booking.cancelled_at else None,
            can_cancel=not booking.is_cancelled and not event.has_started(now),
        )
