"""Request and response bodies for /api/events (docs/api-contract.md)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated

from fastapi import Depends, Query
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

from app.models import Category, Event
from app.models.event import CODE_PATTERN
from app.repositories.events import EventFilters, EventSales, SortOrder
from app.services.event_service import EventDetails

MAX_SEATS_PER_CHANGE = 100_000
CENT = Decimal("0.01")

# Normalised (trim + upper-case) by a "before" validator on the model: Pydantic checks a
# pattern before applying to_upper, so `rock-2027` would otherwise be rejected.
EventCode = Annotated[str, StringConstraints(pattern=CODE_PATTERN)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
# max_digits=10 / decimal_places=2 mirror NUMERIC(10, 2): at most 99,999,999.99.
Price = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]
SeatCount = Annotated[int, Field(ge=1, le=MAX_SEATS_PER_CHANGE, strict=True)]


def _to_utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


class EventFields(BaseModel):
    """Fields shared by create and update."""

    model_config = ConfigDict(extra="forbid")

    code: EventCode
    name: Label
    venue: Label
    category: Category
    description: Description | None = None
    # AwareDatetime: a time without a UTC offset is ambiguous, so it is rejected.
    starts_at: AwareDatetime
    ticket_price: Price

    @field_validator("code", mode="before")
    @classmethod
    def _normalise_code(cls, value: object) -> object:
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("starts_at")
    @classmethod
    def _starts_at_in_utc(cls, value: datetime) -> datetime:
        return _to_utc(value)

    @field_validator("ticket_price")
    @classmethod
    def _two_decimal_places(cls, value: Decimal) -> Decimal:
        return value.quantize(CENT)

    @field_validator("description")
    @classmethod
    def _blank_description_is_none(cls, value: str | None) -> str | None:
        return value or None

    def details(self) -> EventDetails:
        return EventDetails(
            code=self.code,
            name=self.name,
            venue=self.venue,
            category=self.category.value,
            description=self.description,
            starts_at=self.starts_at,
            ticket_price=self.ticket_price,
        )


class EventCreate(EventFields):
    # Seats are set here once; afterwards only bookings, cancellations and add-seats
    # change them (ADR-015).
    seats_available: SeatCount


class EventUpdate(EventFields):
    """PUT body: every editable field, and no seats (sending them is a 422)."""


class AddSeatsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    seats: SeatCount


class EventResponse(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    venue: str
    category: str
    description: str | None
    starts_at: datetime
    ticket_price: Decimal
    total_seats: int
    seats_available: int
    # Computed with the server's clock so the UI never decides time rules itself.
    is_bookable: bool

    @classmethod
    def of(cls, event: Event, now: datetime) -> "EventResponse":
        return cls(
            id=event.id,
            code=event.code,
            name=event.name,
            venue=event.venue,
            category=event.category,
            description=event.description,
            starts_at=_to_utc(event.starts_at),
            ticket_price=event.ticket_price,
            total_seats=event.total_seats,
            seats_available=event.seats_available,
            is_bookable=event.is_bookable(now),
        )


class EventWithSales(EventResponse):
    seats_sold: int
    revenue: Decimal
    is_deleted: bool

    @classmethod
    def of_sales(cls, sales: EventSales, now: datetime) -> "EventWithSales":
        return cls(
            **EventResponse.of(sales.event, now).model_dump(),
            seats_sold=sales.seats_sold,
            revenue=sales.revenue.quantize(CENT),
            is_deleted=sales.event.deleted_at is not None,
        )


def _search_filters(
    name: Annotated[str | None, Query(max_length=200, description="part of the name")] = None,
    venue: Annotated[str | None, Query(max_length=200, description="part of the venue")] = None,
    category: Category | None = None,
    date_from: Annotated[
        AwareDatetime | None, Query(description="earliest start, inclusive, with offset")
    ] = None,
    date_to: Annotated[
        AwareDatetime | None, Query(description="latest start, inclusive, with offset")
    ] = None,
    min_price: Annotated[Decimal | None, Query(ge=0)] = None,
    max_price: Annotated[Decimal | None, Query(ge=0)] = None,
) -> EventFilters:
    return EventFilters(
        name=name.strip() if name else None,
        venue=venue.strip() if venue else None,
        category=category.value if category else None,
        starts_from=date_from,
        starts_to=date_to,
        min_price=min_price,
        max_price=max_price,
    )


SearchFilters = Annotated[EventFilters, Depends(_search_filters)]
SortQuery = Annotated[SortOrder, Query()]
