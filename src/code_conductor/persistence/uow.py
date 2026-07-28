from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from types import TracebackType
from typing import Self

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from code_conductor.persistence.engine import (
    create_engine,
    create_schema,
    create_session_factory,
)
from code_conductor.persistence.repositories import (
    ApprovalRepository,
    ArtifactRepository,
    EventRepository,
    ExecutionProfileRepository,
    ProviderSessionRepository,
    StepRepository,
    UsageRepository,
    WorkflowRepository,
)


@dataclass(frozen=True, slots=True)
class Repositories:
    """The repositories that share one transaction."""

    workflows: WorkflowRepository
    steps: StepRepository
    events: EventRepository
    artifacts: ArtifactRepository
    approvals: ApprovalRepository
    sessions: ProviderSessionRepository
    usage: UsageRepository
    execution_profiles: ExecutionProfileRepository


class UnitOfWork:
    """One transaction across every repository.

    A run advances by writing state, steps and events together. Sharing a
    transaction means an observer can never see an event for a transition that
    was rolled back.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        # Side effects that must not escape a transaction that rolls back.
        # The application layer appends here; `commit` runs them afterwards.
        self.after_commit: list[Callable[[], None]] = []
        self.repositories = Repositories(
            workflows=WorkflowRepository(session),
            steps=StepRepository(session),
            events=EventRepository(session),
            artifacts=ArtifactRepository(session),
            approvals=ApprovalRepository(session),
            sessions=ProviderSessionRepository(session),
            usage=UsageRepository(session),
            execution_profiles=ExecutionProfileRepository(session),
        )

    @property
    def session(self) -> AsyncSession:
        return self._session

    async def commit(self) -> None:
        await self._session.commit()
        self._run_after_commit()

    async def rollback(self) -> None:
        await self._session.rollback()
        # Whatever was queued describes work that never happened.
        self.after_commit.clear()

    def _run_after_commit(self) -> None:
        callbacks, self.after_commit = self.after_commit, []

        for callback in callbacks:
            callback()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if exc_type is not None:
            await self.rollback()
        else:
            await self.commit()

        await self._session.close()


class Database:
    """Owns the engine and hands out units of work."""

    def __init__(self, url: str | None = None, *, engine: AsyncEngine | None = None):
        self._engine = engine or create_engine(url)
        self._factory: async_sessionmaker[AsyncSession] = create_session_factory(
            self._engine
        )

    @property
    def engine(self) -> AsyncEngine:
        return self._engine

    async def create_schema(self) -> None:
        await create_schema(self._engine)

    async def dispose(self) -> None:
        await self._engine.dispose()

    @asynccontextmanager
    async def unit_of_work(self) -> AsyncIterator[UnitOfWork]:
        unit = UnitOfWork(self._factory())

        async with unit:
            yield unit
