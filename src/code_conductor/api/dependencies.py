"""Application wiring for the HTTP layer.

The API owns no business logic. It resolves the orchestrator and repositories,
translates domain errors into HTTP problems, and gets out of the way.
"""

import asyncio
from collections.abc import Coroutine
from dataclasses import dataclass, field
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status

from code_conductor.application.artifacts import ArtifactStore
from code_conductor.application.events import EventBroker
from code_conductor.application.orchestrator import (
    OrchestratorDependencies,
    RunOrchestrator,
)
from code_conductor.config.loader import load_config
from code_conductor.config.schema import CodeConductorConfig
from code_conductor.persistence.uow import Database


@dataclass
class AppState:
    """Everything the process owns for the life of the server."""

    database: Database
    config: CodeConductorConfig
    orchestrator: RunOrchestrator
    broker: EventBroker
    # Background run tasks, kept referenced so the event loop cannot collect
    # them mid-flight.
    tasks: dict[UUID, asyncio.Task[object]] = field(default_factory=dict)

    async def close(self) -> None:
        for task in list(self.tasks.values()):
            task.cancel()

        await self.database.dispose()

    def schedule(
        self,
        workflow_id: UUID,
        coroutine: Coroutine[Any, Any, object],
    ) -> None:
        """Run a workflow outside the request, so HTTP never blocks on a CLI.

        A run has at most one driver. Scheduling a second one — an approval
        arriving while the previous drive is still looping — replaces the first
        rather than racing it.
        """
        previous = self.tasks.get(workflow_id)

        if previous is not None and not previous.done():
            previous.cancel()

        task = asyncio.ensure_future(coroutine)
        self.tasks[workflow_id] = task
        task.add_done_callback(
            lambda finished: (
                self.tasks.pop(workflow_id, None)
                if self.tasks.get(workflow_id) is finished
                else None
            )
        )


def build_state(
    *,
    database_url: str | None = None,
    config: CodeConductorConfig | None = None,
    artifacts_root: str | None = None,
) -> AppState:
    resolved_config = config or load_config()
    database = Database(database_url)
    broker = EventBroker()
    orchestrator = RunOrchestrator(
        OrchestratorDependencies(
            database=database,
            config=resolved_config,
            broker=broker,
            artifacts=ArtifactStore(artifacts_root),
        )
    )

    return AppState(
        database=database,
        config=resolved_config,
        orchestrator=orchestrator,
        broker=broker,
    )


def get_state(request: Request) -> AppState:
    state: AppState | None = getattr(request.app.state, "code_conductor", None)

    if state is None:  # pragma: no cover - the app always sets this on startup
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "not_ready", "message": "The application is not ready."},
        )

    return state


StateDependency = Annotated[AppState, Depends(get_state)]
