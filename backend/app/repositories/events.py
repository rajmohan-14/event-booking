"""Queries for events. Every query excludes soft-deleted events unless it says otherwise."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Event


def get_by_code(session: Session, code: str) -> Event | None:
    """Any event with this code, deleted or not: codes stay reserved after deletion."""
    return session.scalar(select(Event).where(Event.code == code))


def get_active(session: Session, event_id: uuid.UUID, *, for_update: bool = False) -> Event | None:
    """A non-deleted event. ``for_update`` takes a row lock until the transaction ends."""
    query = select(Event).where(Event.id == event_id, Event.deleted_at.is_(None))
    if for_update:
        query = query.with_for_update()
    return session.scalar(query)
