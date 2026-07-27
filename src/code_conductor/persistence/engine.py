import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from code_conductor.persistence.models import Base

DEFAULT_DATABASE_URL = "sqlite+aiosqlite:///./code-conductor.db"
ENV_DATABASE_URL = "CODE_CONDUCTOR_DATABASE_URL"


def database_url(override: str | None = None) -> str:
    """Resolve the database URL from the argument, environment or default."""
    if override:
        return override

    return os.environ.get(ENV_DATABASE_URL) or DEFAULT_DATABASE_URL


def sync_database_url(url: str) -> str:
    """Return the blocking form of a URL, which Alembic needs for migrations."""
    return url.replace("+aiosqlite", "").replace("+asyncpg", "+psycopg")


def _configure_sqlite(engine: AsyncEngine) -> None:
    """Give SQLite real transaction boundaries.

    By default the Python SQLite driver manages transactions itself and never
    opens one for a SELECT. Two reads inside the same "transaction" therefore
    see two different committed snapshots, which lets a caller assemble one
    object from rows that never existed together.

    Handing transaction control to SQLAlchemy and emitting BEGIN explicitly
    gives every unit of work a single, stable snapshot. WAL keeps readers and
    writers from blocking each other, and a busy timeout absorbs brief lock
    contention instead of failing.
    """

    @event.listens_for(engine.sync_engine, "connect")
    def _on_connect(dbapi_connection: Any, _record: Any) -> None:
        dbapi_connection.isolation_level = None

        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.execute("PRAGMA foreign_keys=ON")
        finally:
            cursor.close()

    @event.listens_for(engine.sync_engine, "begin")
    def _on_begin(connection: Any) -> None:
        # IMMEDIATE rather than a plain BEGIN. A deferred transaction takes a
        # read lock first and must upgrade when it writes; SQLite refuses that
        # upgrade outright if anyone else wrote in between, and no busy timeout
        # can rescue it. Taking the write lock up front makes every unit of work
        # serialize cleanly instead, which is what an atomic transition needs.
        # Transactions here are short: provider CLIs and git run outside them.
        connection.exec_driver_sql("BEGIN IMMEDIATE")


def create_engine(url: str | None = None) -> AsyncEngine:
    """Create the async engine, ensuring a file-backed SQLite path exists."""
    resolved = database_url(url)

    if resolved.startswith("sqlite") and ":memory:" not in resolved:
        _, _, location = resolved.partition(":///")
        if location:
            Path(location).expanduser().resolve().parent.mkdir(
                parents=True, exist_ok=True
            )

    engine = create_async_engine(resolved, future=True)

    if resolved.startswith("sqlite"):
        _configure_sqlite(engine)

    return engine


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        engine,
        expire_on_commit=False,
        autoflush=False,
    )


async def create_schema(engine: AsyncEngine) -> None:
    """Create every table, for tests and for a first run without Alembic."""
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)


async def drop_schema(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)


@asynccontextmanager
async def session_scope(
    factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Run a unit of work, committing on success and rolling back on failure."""
    session = factory()

    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()
