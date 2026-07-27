"""Event publishing.

Every event is persisted first and broadcast second. A subscriber therefore
never sees an event that a rolled-back transaction did not actually produce,
and a subscriber that connects late can replay everything from storage.

Events deliberately carry conclusions only — summaries, commands, results,
artifact ids, short justifications. Raw model reasoning is never published.
"""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import suppress
from dataclasses import dataclass, field
from uuid import UUID

from code_conductor.domain.enums import (
    AgentRole,
    EventSourceType,
    WorkflowEventType,
    WorkflowStage,
)
from code_conductor.domain.events import WorkflowEvent
from code_conductor.persistence.repositories import EventRepository

MAX_MESSAGE_LENGTH = 1_000
SUBSCRIBER_QUEUE_SIZE = 512


def _clip(message: str) -> str:
    stripped = message.strip() or "(no message)"

    if len(stripped) <= MAX_MESSAGE_LENGTH:
        return stripped

    return f"{stripped[: MAX_MESSAGE_LENGTH - 3]}..."


@dataclass
class EventBroker:
    """In-process fan-out of newly persisted events.

    This is intentionally not a message queue: a single CodeConductor process
    owns its runs, and the database is the durable log. Subscribers that miss
    a broadcast recover by replaying from a sequence number.
    """

    _subscribers: dict[UUID, set[asyncio.Queue[WorkflowEvent]]] = field(
        default_factory=dict
    )

    def publish(self, event: WorkflowEvent) -> None:
        for queue in tuple(self._subscribers.get(event.workflow_id, ())):
            # A slow consumer must never stall the run that is producing.
            with suppress(asyncio.QueueFull):
                queue.put_nowait(event)

    async def subscribe(
        self,
        workflow_id: UUID,
    ) -> AsyncGenerator[WorkflowEvent, None]:
        queue: asyncio.Queue[WorkflowEvent] = asyncio.Queue(
            maxsize=SUBSCRIBER_QUEUE_SIZE
        )
        self._subscribers.setdefault(workflow_id, set()).add(queue)

        try:
            while True:
                yield await queue.get()
        finally:
            listeners = self._subscribers.get(workflow_id)
            if listeners is not None:
                listeners.discard(queue)
                if not listeners:
                    self._subscribers.pop(workflow_id, None)

    def subscriber_count(self, workflow_id: UUID) -> int:
        return len(self._subscribers.get(workflow_id, ()))


class EventPublisher:
    """Persists an event, then broadcasts it."""

    def __init__(self, repository: EventRepository, broker: EventBroker) -> None:
        self._repository = repository
        self._broker = broker

    async def publish(
        self,
        *,
        workflow_id: UUID,
        event_type: WorkflowEventType,
        message: str,
        stage: WorkflowStage | None = None,
        agent_role: AgentRole | None = None,
        data: dict[str, object] | None = None,
        artifact_ids: tuple[str, ...] = (),
    ) -> WorkflowEvent:
        source = (
            EventSourceType.AGENT if agent_role is not None else EventSourceType.SYSTEM
        )
        event = WorkflowEvent(
            workflow_id=workflow_id,
            # Storage assigns the real sequence; this placeholder only satisfies
            # the contract's lower bound before the row exists.
            sequence=1,
            event_type=event_type,
            source=source,
            agent_role=agent_role,
            stage=stage,
            message=_clip(message),
            data=data or {},  # type: ignore[arg-type]
            artifact_ids=artifact_ids,
        )

        stored = await self._repository.append(event)
        self._broker.publish(stored)

        return stored
