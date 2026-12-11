"""create events table

Revision ID: 95cc0ebdb375
Revises: 2193ab178eda
Create Date: 2026-12-11 06:48:35.838292+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "95cc0ebdb375"
down_revision: str | None = "2193ab178eda"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("venue", sa.String(length=200), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ticket_price", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("total_seats", sa.Integer(), nullable=False),
        sa.Column("seats_available", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "category IN ('concert', 'conference', 'sports', 'theatre', 'comedy', 'workshop')",
            name=op.f("ck_events_category_allowed"),
        ),
        sa.CheckConstraint("code ~ '^[A-Z0-9-]{3,32}$'", name=op.f("ck_events_code_format")),
        sa.CheckConstraint(
            "seats_available <= total_seats", name=op.f("ck_events_seats_within_total")
        ),
        sa.CheckConstraint(
            "seats_available >= 0", name=op.f("ck_events_seats_available_non_negative")
        ),
        sa.CheckConstraint("ticket_price >= 0", name=op.f("ck_events_ticket_price_non_negative")),
        sa.CheckConstraint("total_seats >= 0", name=op.f("ck_events_total_seats_non_negative")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_events")),
        sa.UniqueConstraint("code", name=op.f("uq_events_code")),
    )
    op.create_index(
        "ix_events_active_category_starts_at",
        "events",
        ["category", "starts_at"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_events_active_starts_at",
        "events",
        ["starts_at"],
        unique=False,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "ix_events_active_starts_at",
        table_name="events",
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.drop_index(
        "ix_events_active_category_starts_at",
        table_name="events",
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.drop_table("events")
