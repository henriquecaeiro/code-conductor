import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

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


def create_engine(url: str | None = None) -> AsyncEngine:
    """Create the async engine, ensuring a file-backed SQLite path exists."""
    resolved = database_url(url)

    if resolved.startswith("sqlite") and ":memory:" not in resolved:
        _, _, location = resolved.partition(":///")
        if location:
            Path(location).expanduser().resolve().parent.mkdir(
                parents=True, exist_ok=True
            )

    return create_async_engine(resolved, future=True)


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
