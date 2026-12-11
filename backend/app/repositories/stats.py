"""Aggregate figures for the admin dashboard, computed entirely in the database."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Booking, BookingStatus, Event


@dataclass(frozen=True)
class Summary:
    revenue: Decimal
    tickets_sold: int
    confirmed_bookings: int
    cancelled_bookings: int
    upcoming_events: int
    upcoming_capacity: int
    upcoming_seats_available: int


def summary(session: Session, *, now: datetime) -> Summary:
    """Two aggregate queries, each a single pass.

    Bookings: revenue and tickets from confirmed bookings of every event (deleted events
    included: their bookings stay valid), plus confirmed/cancelled counts, using
    PostgreSQL's FILTER clause instead of one query per figure.
    Events: count and seats of live events (not deleted, not started).
    """
    confirmed = Booking.status == BookingStatus.CONFIRMED.value
    revenue, tickets, confirmed_count, cancelled_count = session.execute(
        select(
            func.coalesce(func.sum(Booking.total_price).filter(confirmed), 0),
            func.coalesce(func.sum(Booking.tickets).filter(confirmed), 0),
            func.count().filter(confirmed),
            func.count().filter(Booking.status == BookingStatus.CANCELLED.value),
        )
    ).one()
    events, capacity, available = session.execute(
        select(
            func.count(),
            func.coalesce(func.sum(Event.total_seats), 0),
            func.coalesce(func.sum(Event.seats_available), 0),
        ).where(Event.deleted_at.is_(None), Event.starts_at > now)
    ).one()
    return Summary(
        revenue=Decimal(revenue),
        tickets_sold=int(tickets),
        confirmed_bookings=int(confirmed_count),
        cancelled_bookings=int(cancelled_count),
        upcoming_events=int(events),
        upcoming_capacity=int(capacity),
        upcoming_seats_available=int(available),
    )
