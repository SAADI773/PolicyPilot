"""Alembic environment configured for PolicyPilot (MySQL/TiDB & SQLite)."""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app import models as _models  # noqa: F401 - register all ORM models on Base.metadata
from app.config import settings
from app.database import Base

config = context.config

# Only configure logging from alembic.ini when invoked via Alembic CLI
# (skip overriding host application/pytest logging when connection is supplied).
if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _get_url() -> str:
    configured = config.get_main_option("sqlalchemy.url")
    return configured.strip() if configured and configured.strip() else settings.database_url


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = _get_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=url.startswith("sqlite"),
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode, reusing a supplied connection when present."""
    supplied_connection = config.attributes.get("connection")
    if supplied_connection is not None:
        context.configure(
            connection=supplied_connection,
            target_metadata=target_metadata,
            render_as_batch=supplied_connection.dialect.name == "sqlite",
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()
        return

    url = _get_url()
    connect_args: dict = {}
    if not url.startswith("sqlite"):
        ssl_ca_path = settings.resolve_ssl_ca_path()
        if ssl_ca_path:
            connect_args["ssl"] = {
                "ca": ssl_ca_path,
                "check_hostname": settings.db_ssl_verify_identity,
            }

    connectable = create_engine(
        url,
        poolclass=pool.NullPool,
        connect_args=connect_args,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=connection.dialect.name == "sqlite",
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()

    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
