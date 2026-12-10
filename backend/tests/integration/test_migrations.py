"""The Alembic migrations and the ORM models must describe the same schema.

If someone changes a model and forgets the migration (or the reverse), the app would run
against a schema it does not expect. This test fails instead.
"""

from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Engine

import app.models  # noqa: F401  (registers every model on Base.metadata)
from app.db.base import Base


def test_migrations_match_models(db_engine: Engine) -> None:
    with db_engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        differences = compare_metadata(context, Base.metadata)

    assert differences == []
