"""Queries for bookings. Thin by design: no business rules here (ADR-004)."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Booking


def get_by_idempotency_key(session: Session, user_id: uuid.UUID, key: str) -> Booking | None:
    return session.scalar(
        select(Booking).where(Booking.user_id == user_id, Booking.idempotency_key == key)
    )


def list_for_user(
    session: Session, user_id: uuid.UUID, *, offset: int, limit: int
) -> tuple[list[Booking], int]:
    """A user's bookings, newest first (id breaks ties so pages are stable)."""
    query = select(Booking).where(Booking.user_id == user_id)
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    page = session.scalars(
        query.order_by(Booking.created_at.desc(), Booking.id.desc()).offset(offset).limit(limit)
    ).all()
    return list(page), total


def get(session: Session, booking_id: uuid.UUID, *, for_update: bool = False) -> Booking | None:
    query = select(Booking).where(Booking.id == booking_id)
    if for_update:
        # of=Booking: lock only the booking row here; its event is locked separately and first.
        query = query.with_for_update(of=Booking).execution_options(populate_existing=True)
    return session.scalar(query)
