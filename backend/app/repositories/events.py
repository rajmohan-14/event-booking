"""Queries for events. Every query excludes soft-deleted events unless it says otherwise."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models import Booking, BookingStatus, Event


def get_by_code(session: Session, code: str) -> Event | None:
    """Any event with this code, deleted or not: codes stay reserved after deletion."""
    return session.scalar(select(Event).where(Event.code == code))


def get_active(session: Session, event_id: uuid.UUID, *, for_update: bool = False) -> Event | None:
    """A non-deleted event. ``for_update`` takes a row lock until the transaction ends."""
    query = select(Event).where(Event.id == event_id, Event.deleted_at.is_(None))
    return session.scalar(_locked(query) if for_update else query)


def get_any(session: Session, event_id: uuid.UUID, *, for_update: bool = False) -> Event | None:
    """An event whether or not it is deleted (bookings of deleted events stay valid)."""
    query = select(Event).where(Event.id == event_id)
    return session.scalar(_locked(query) if for_update else query)


def _locked(query: Select[Event]) -> Select[Event]:
    """SELECT ... FOR UPDATE, refreshing any copy of the row the session already holds.

    Without populate_existing, an Event loaded earlier in the same session (e.g. through a
    booking's relationship) would keep its old seat count even after the lock is taken.
    """
    return query.with_for_update().execution_options(populate_existing=True)


@dataclass(frozen=True)
class EventFilters:
    """Search criteria; ``None`` means "any". Combined with AND."""

    name: str | None = None
    venue: str | None = None
    category: str | None = None
    starts_from: datetime | None = None
    starts_to: datetime | None = None
    min_price: Decimal | None = None
    max_price: Decimal | None = None


class SortOrder(StrEnum):
    STARTS_AT = "starts_at"
    STARTS_AT_DESC = "-starts_at"
    PRICE = "ticket_price"
    PRICE_DESC = "-ticket_price"


# Every ordering ends in a unique column (code), giving a total order: consecutive pages
# never overlap or skip rows that tie on the sort key.
_ORDERINGS: dict[SortOrder, tuple[Any, ...]] = {
    SortOrder.STARTS_AT: (Event.starts_at, Event.code),
    SortOrder.STARTS_AT_DESC: (Event.starts_at.desc(), Event.code),
    SortOrder.PRICE: (Event.ticket_price, Event.starts_at, Event.code),
    SortOrder.PRICE_DESC: (Event.ticket_price.desc(), Event.starts_at, Event.code),
}


def search_upcoming(
    session: Session,
    *,
    now: datetime,
    filters: EventFilters,
    sort: SortOrder,
    offset: int,
    limit: int,
) -> tuple[list[Event], int]:
    """Non-deleted events starting after ``now`` that match ``filters``, and their count."""
    query = select(Event).where(Event.deleted_at.is_(None), Event.starts_at > now)
    if filters.name:
        query = query.where(Event.name.ilike(_containing(filters.name), escape="\\"))
    if filters.venue:
        query = query.where(Event.venue.ilike(_containing(filters.venue), escape="\\"))
    if filters.category:
        query = query.where(Event.category == filters.category)
    if filters.starts_from is not None:
        query = query.where(Event.starts_at >= filters.starts_from)
    if filters.starts_to is not None:
        query = query.where(Event.starts_at <= filters.starts_to)
    if filters.min_price is not None:
        query = query.where(Event.ticket_price >= filters.min_price)
    if filters.max_price is not None:
        query = query.where(Event.ticket_price <= filters.max_price)

    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    page = session.scalars(query.order_by(*_ORDERINGS[sort]).offset(offset).limit(limit)).all()
    return list(page), total


def _containing(term: str) -> str:
    """An ILIKE pattern matching ``term`` anywhere, with its wildcards taken literally.

    Without escaping, a search for "50%" would become %50%% and match "500 Club".
    """
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


@dataclass(frozen=True)
class EventSales:
    event: Event
    seats_sold: int
    revenue: Decimal


def list_with_sales(session: Session, *, offset: int, limit: int) -> tuple[list[EventSales], int]:
    """Every event (past and deleted included), latest-starting first, with the tickets and
    revenue of its confirmed bookings. One query: sales are summed per event in a subquery
    (served by the (event_id, status) index) and joined to the events.
    """
    sales = (
        select(
            Booking.event_id,
            func.sum(Booking.tickets).label("seats_sold"),
            func.sum(Booking.total_price).label("revenue"),
        )
        .where(Booking.status == BookingStatus.CONFIRMED.value)
        .group_by(Booking.event_id)
        .subquery()
    )
    query = (
        select(
            Event,
            func.coalesce(sales.c.seats_sold, 0),
            func.coalesce(sales.c.revenue, 0),
        )
        .outerjoin(sales, sales.c.event_id == Event.id)
        .order_by(Event.starts_at.desc(), Event.code)
    )
    total = session.scalar(select(func.count()).select_from(Event)) or 0
    rows = session.execute(query.offset(offset).limit(limit)).all()
    return [EventSales(event, int(sold), Decimal(revenue)) for event, sold, revenue in rows], total
