from alembic import context

import main  # noqa: F401  # Register all models before comparing metadata
from db import Base, engine

with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
