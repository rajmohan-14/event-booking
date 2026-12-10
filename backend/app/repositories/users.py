"""Queries for users. Thin by design: no business rules here (ADR-004)."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User


def get_by_email(session: Session, email: str) -> User | None:
    """Look up by an already-normalised (trimmed, lower-case) email."""
    return session.scalar(select(User).where(User.email == email))


def get_by_id(session: Session, user_id: uuid.UUID) -> User | None:
    return session.get(User, user_id)
