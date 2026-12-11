"""Queries for events. Every query excludes soft-deleted events unless it says otherwise."""

import uuid
from datetime import datetime

from sqlalchemy import Select, func, select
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


def list_upcoming(
    session: Session, *, now: datetime, offset: int, limit: int
) -> tuple[list[Event], int]:
    """Non-deleted events starting after ``now``, soonest first, and the total count.

    Ordered by (starts_at, code): a total order, so consecutive pages never overlap or skip
    events that start at the same moment.
    """
    query = _upcoming(now)
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    page = session.scalars(
        query.order_by(Event.starts_at, Event.code).offset(offset).limit(limit)
    ).all()
    return list(page), total


def _upcoming(now: datetime) -> Select[Event]:
    return select(Event).where(Event.deleted_at.is_(None), Event.starts_at > now)
