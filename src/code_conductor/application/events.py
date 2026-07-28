"""Event publishing.

Events are persisted inside the run's transaction and broadcast **after that
transaction commits**, so a subscriber can never observe an event for a
transition that was rolled back.

Events deliberately carry conclusions only — summaries, commands, results,
artifact ids, short justifications. Raw model reasoning is never published, and
every message is redacted before it is stored.
"""

import asyncio
from dataclasses import dataclass, field
from types import TracebackType
from typing import Self
from uuid import UUID

from code_conductor.domain.enums import (
    AgentRole,
    EventSourceType,
    WorkflowEventType,
    WorkflowStage,
)
from code_conductor.domain.events import WorkflowEvent
from code_conductor.persistence.repositories import EventRepository
from code_conductor.providers.redaction import redact_secrets

MAX_MESSAGE_LENGTH = 1_000
SUBSCRIBER_QUEUE_SIZE = 512


def _clip(message: str) -> str:
    # Redaction runs before storage: an event message can quote provider output.
    stripped = redact_secrets(message).strip() or "(no message)"

    if len(stripped) <= MAX_MESSAGE_LENGTH:
        return stripped

    return f"{stripped[: MAX_MESSAGE_LENGTH - 3]}..."


class Subscription:
    """A live feed of one run's events.

    This is a queue rather than an async generator on purpose: waiting on a
    generator with a timeout cancels it, which would silently end the stream at
    the first heartbeat.
    """

    def __init__(self, broker: "EventBroker", workflow_id: UUID) -> None:
        self._broker = broker
        self._workflow_id = workflow_id
        self.queue: asyncio.Queue[WorkflowEvent] = asyncio.Queue(
            maxsize=SUBSCRIBER_QUEUE_SIZE
        )
        # Set when the queue overflows. The reader then refills from storage
        # instead of trusting the live feed, so a slow client loses nothing.
        self.dropped = False

    async def next_event(self, *, timeout: float) -> WorkflowEvent | None:
        """Return the next event, or None when the wait times out."""
        try:
            return await asyncio.wait_for(self.queue.get(), timeout=timeout)
        except TimeoutError:
            return None

    def close(self) -> None:
        self._broker.unsubscribe(self._workflow_id, self)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()


@dataclass
class EventBroker:
    """In-process fan-out of committed events.

    This is intentionally not a message queue: a single CodeConductor process
    owns its runs, and the database is the durable log. A subscriber that misses
    a broadcast recovers by replaying from a sequence number.
    """

    _subscribers: dict[UUID, set[Subscription]] = field(default_factory=dict)

    def subscribe(self, workflow_id: UUID) -> Subscription:
        subscription = Subscription(self, workflow_id)
        self._subscribers.setdefault(workflow_id, set()).add(subscription)

        return subscription

    def unsubscribe(self, workflow_id: UUID, subscription: Subscription) -> None:
        listeners = self._subscribers.get(workflow_id)

        if listeners is None:
            return

        listeners.discard(subscription)

        if not listeners:
            self._subscribers.pop(workflow_id, None)

    def publish(self, event: WorkflowEvent) -> None:
        for subscription in tuple(self._subscribers.get(event.workflow_id, ())):
            try:
                subscription.queue.put_nowait(event)
            except asyncio.QueueFull:
                # A slow consumer must never stall the run producing events.
                # Flagging the gap lets the reader recover from storage.
                subscription.dropped = True

    def subscriber_count(self, workflow_id: UUID) -> int:
        return len(self._subscribers.get(workflow_id, ()))


class EventPublisher:
    """Persists an event now and queues its broadcast for after the commit."""

    def __init__(
        self,
        repository: EventRepository,
        broker: EventBroker,
        *,
        outbox: list[WorkflowEvent] | None = None,
    ) -> None:
        self._repository = repository
        self._broker = broker
        self._outbox = outbox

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

        if self._outbox is None:
            self._broker.publish(stored)
        else:
            self._outbox.append(stored)

        return stored
