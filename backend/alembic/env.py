import asyncio
import sys
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context

# Make the app package importable regardless of where alembic is invoked from.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings  # noqa: E402
from app.models import Base  # noqa: E402

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# The URL comes from backend/.env via app settings, never from alembic.ini.
config.set_main_option("sqlalchemy.url", settings.database_url)

# Interpret the config file for Python logging.
# This line sets up loggers basically. disable_existing_loggers=False (CK-36):
# fileConfig's default silently DISABLES every logger that already exists
# when it runs — and in the test suite the migration runs from a session
# fixture after the application modules (and their loggers) are imported,
# so `covey-keep.worker` and every other app logger emitted nothing for the
# whole session and a caplog-based "this line was logged" / "this value
# was never logged" assertion could not see either. Found pinning the
# worker's post-commit delete log line; it also makes CK-34's never-log
# pins on the intent endpoint genuinely able to catch a leak through an
# app logger. On Render the pre-deploy `alembic upgrade head` is its own
# process, so nothing there changes.
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata

# No `include_object` hook (CK-77). From CK-76 to CK-77 one stood here, passing
# `groups.backup_admin_person_id` and its FK over for autogenerate — the one
# column the models no longer mapped that the database still held, between
# the release that stopped reading it and the migration that dropped it
# (0034). Nothing in the database now lives outside the models, which is the
# state `alembic check` exists to prove; a hook here again would be a second
# column living outside the models, the defect the hook must never hide.

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """In this scenario we need to create an Engine
    and associate a connection with the context.

    """

    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        # A migration's error lands in Render's pre-deploy log: never with the
        # statement's parameters, which hold whatever a backfill was moving
        # (CK-107; the API's and the worker's engines since CK-102's fix-up).
        hide_parameters=True,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""

    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
