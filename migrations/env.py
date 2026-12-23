"""Alembic environment for the current DevHub AI application.

This chain is deliberately separate from the legacy 22-table DevHub schema
(``0001_foundation`` .. ``0004_profile``).  The guard below refuses to run
against that database unless explicitly overridden.
"""

from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, pool, text

from devhub.config import FAIL_CLOSED_ENVIRONMENTS, normalize_database_url
from devhub.orm import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _database_url() -> str:
    url = context.get_x_argument(as_dictionary=True).get("dburl") or os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "DATABASE_URL is required for Alembic; refusing to guess a database"
        )
    url = normalize_database_url(url)
    environment = (os.getenv("ENVIRONMENT") or os.getenv("APP_ENV") or "development").lower()
    if url.startswith("sqlite") and environment in FAIL_CLOSED_ENVIRONMENTS:
        raise RuntimeError("SQLite is not supported in production/staging")
    return url


def _guard_legacy_database(connection) -> None:
    if os.getenv("ALLOW_LEGACY_DATABASE") == "1":
        return
    inspector = inspect(connection)
    tables = set(inspector.get_table_names())
    if "organizations" in tables:
        raise RuntimeError(
            "Refusing to migrate the legacy 22-table DevHub database. "
            "This migration chain belongs to the current 7-table application."
        )
    if "alembic_version" in tables:
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
        known = {rev.revision for rev in ScriptDirectory.from_config(config).walk_revisions()}
        if revision and revision not in known:
            raise RuntimeError(
                f"Database is at unknown revision {revision!r}; refusing to touch it. "
                "Set ALLOW_LEGACY_DATABASE=1 only if you are certain."
            )


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_database_url(), poolclass=pool.NullPool)
    try:
        with engine.begin() as connection:
            _guard_legacy_database(connection)
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
                compare_server_default=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
