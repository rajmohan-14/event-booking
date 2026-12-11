"""Queries for bookings. Thin by design: no business rules here (ADR-004)."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Booking


def get_by_idempotency_key(session: Session, user_id: uuid.UUID, key: str) -> Booking | None:
    return session.scalar(
        select(Booking).where(Booking.user_id == user_id, Booking.idempotency_key == key)
    )
