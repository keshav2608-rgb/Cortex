"""Migrate local SQLite, including pre-Alembic databases matching the known schema."""

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import inspect

import main  # noqa: F401
from db import Base, engine

if __name__ == "__main__":
    if engine.dialect.name != "sqlite":
        raise SystemExit("Use alembic upgrade head")
    config = Config("alembic.ini")
    tables = set(inspect(engine).get_table_names())
    if tables and "alembic_version" not in tables:
        with engine.connect() as conn:
            if compare_metadata(MigrationContext.configure(conn), Base.metadata):
                raise SystemExit(
                    "Unknown legacy schema. Back up this file and migrate separately."
                )
        command.stamp(config, "0003")
    command.upgrade(config, "head")
