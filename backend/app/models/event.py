"""Events that customers can book."""

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, Index, Numeric, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Category(StrEnum):
    CONCERT = "concert"
    CONFERENCE = "conference"
    SPORTS = "sports"
    THEATRE = "theatre"
    COMEDY = "comedy"
    WORKSHOP = "workshop"


CODE_PATTERN = r"^[A-Z0-9-]{3,32}$"
_CATEGORIES_SQL = ", ".join(f"'{category.value}'" for category in Category)
_ACTIVE = text("deleted_at IS NULL")


class Event(Base):
    __tablename__ = "events"
    __mapper_args__ = {"eager_defaults": True}
    __table_args__ = (
        CheckConstraint(f"code ~ '{CODE_PATTERN}'", name="code_format"),
        CheckConstraint(f"category IN ({_CATEGORIES_SQL})", name="category_allowed"),
        CheckConstraint("ticket_price >= 0", name="ticket_price_non_negative"),
        CheckConstraint("total_seats >= 0", name="total_seats_non_negative"),
        # The last line of defence against overselling (ADR-005).
        CheckConstraint("seats_available >= 0", name="seats_available_non_negative"),
        CheckConstraint("seats_available <= total_seats", name="seats_within_total"),
        # Partial indexes: listings and searches only ever read events that are not deleted.
        Index("ix_events_active_starts_at", "starts_at", postgresql_where=_ACTIVE),
        Index(
            "ix_events_active_category_starts_at",
            "category",
            "starts_at",
            postgresql_where=_ACTIVE,
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    venue: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(32))
    description: Mapped[str | None] = mapped_column(Text)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ticket_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    total_seats: Mapped[int]
    seats_available: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    def has_started(self, now: datetime) -> bool:
        return self.starts_at <= now

    def is_bookable(self, now: datetime) -> bool:
        return self.deleted_at is None and not self.has_started(now) and self.seats_available > 0
