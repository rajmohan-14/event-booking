"""ORM models. Every model module is imported here so Alembic sees all tables."""

from app.models.user import Role, User

__all__ = ["Role", "User"]
