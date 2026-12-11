"""Queries for bookings. Thin by design: no business rules here (ADR-004)."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Booking, BookingStatus, Event


def get_by_idempotency_key(session: Session, user_id: uuid.UUID, key: str) -> Booking | None:
    return session.scalar(
        select(Booking).where(Booking.user_id == user_id, Booking.idempotency_key == key)
    )


class BookingView(StrEnum):
    """The My Bookings tabs."""

    UPCOMING = "upcoming"
    PAST = "past"
    CANCELLED = "cancelled"


def list_for_user(
    session: Session,
    user_id: uuid.UUID,
    *,
    view: BookingView | None,
    now: datetime,
    offset: int,
    limit: int,
) -> tuple[list[Booking], int]:
    """A user's bookings, optionally narrowed to one view, each in its natural reading order.

    Without a view: every booking, newest first. Booking.id ends every ordering, so pages
    are stable when the sort key ties.
    """
    query = (
        select(Booking).join(Event, Event.id == Booking.event_id).where(Booking.user_id == user_id)
    )
    confirmed = Booking.status == BookingStatus.CONFIRMED.value
    if view is BookingView.UPCOMING:
        query = query.where(confirmed, Event.starts_at > now)
        order: tuple[Any, ...] = (Event.starts_at, Booking.id)
    elif view is BookingView.PAST:
        query = query.where(confirmed, Event.starts_at <= now)
        order = (Event.starts_at.desc(), Booking.id)
    elif view is BookingView.CANCELLED:
        query = query.where(Booking.status == BookingStatus.CANCELLED.value)
        order = (Booking.cancelled_at.desc(), Booking.id)
    else:
        order = (Booking.created_at.desc(), Booking.id.desc())

    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    page = session.scalars(query.order_by(*order).offset(offset).limit(limit)).all()
    return list(page), total


def get(session: Session, booking_id: uuid.UUID, *, for_update: bool = False) -> Booking | None:
    query = select(Booking).where(Booking.id == booking_id)
    if for_update:
        # of=Booking: lock only the booking row here; its event is locked separately and first.
        query = query.with_for_update(of=Booking).execution_options(populate_existing=True)
    return session.scalar(query)
