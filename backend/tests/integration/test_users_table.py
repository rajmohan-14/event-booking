"""Database-level guarantees for users (docs/database.md).

These use raw SQL on purpose: they prove the *database* rejects bad data, independently of
any validation in the application code.
"""

import uuid

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError


def _insert_user(engine: Engine, email: str, role: str | None = None) -> None:
    columns = "id, email, full_name, password_hash" + (", role" if role else "")
    values = ":id, :email, 'Test User', 'not-a-real-hash'" + (", :role" if role else "")
    with engine.begin() as connection:
        connection.execute(
            text(f"INSERT INTO users ({columns}) VALUES ({values})"),
            {"id": uuid.uuid4(), "email": email, "role": role},
        )


def test_new_user_defaults_to_customer_with_creation_time(clean_db: Engine) -> None:
    _insert_user(clean_db, "raj@example.com")

    with clean_db.connect() as connection:
        role, created_at = connection.execute(
            text("SELECT role, created_at FROM users WHERE email = 'raj@example.com'")
        ).one()

    assert role == "customer"
    assert created_at is not None
    assert created_at.tzinfo is not None  # timestamptz, never a naive timestamp


def test_email_is_unique(clean_db: Engine) -> None:
    _insert_user(clean_db, "raj@example.com")

    with pytest.raises(IntegrityError, match="uq_users_email"):
        _insert_user(clean_db, "raj@example.com")


def test_email_must_be_stored_lower_case(clean_db: Engine) -> None:
    # Guarantees "Raj@Example.com" and "raj@example.com" can never be two accounts, even if
    # some future code path forgets to normalise.
    with pytest.raises(IntegrityError, match="ck_users_email_lower_case"):
        _insert_user(clean_db, "Raj@Example.com")


def test_role_must_be_customer_or_admin(clean_db: Engine) -> None:
    with pytest.raises(IntegrityError, match="ck_users_role_allowed"):
        _insert_user(clean_db, "raj@example.com", role="superuser")
