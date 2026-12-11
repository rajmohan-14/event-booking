"""Helpers for interpreting database errors."""

from sqlalchemy.exc import IntegrityError


def violated_constraint(exc: IntegrityError) -> str | None:
    """The name of the constraint an INSERT/UPDATE violated, if PostgreSQL reported one.

    Constraint names are deterministic (see the naming convention in app/db/base.py), so
    services can turn a specific violation, e.g. ``uq_events_code``, into a specific error.
    """
    diagnostics = getattr(exc.orig, "diag", None)
    name = getattr(diagnostics, "constraint_name", None)
    return name if isinstance(name, str) else None
