"""Alembic entrypoint. Schema SQL lives in app/migrations/postgres.sql and is applied
by app.db.ensure_schema, which this revision calls. Idempotent."""
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app.config import get_settings
from app.db import normalize_url

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = None


def run_migrations_online() -> None:
    url = normalize_url(get_settings().resolved_database_url)
    connectable = create_engine(url, poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, transactional_ddl=False)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError("Offline Alembic mode is not supported. Use DATABASE_URL.")
run_migrations_online()
