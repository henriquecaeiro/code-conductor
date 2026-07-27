"""Server-Sent Events for a run.

The stream is resumable. A client reconnects with `Last-Event-ID` (or the
`after` query parameter) and receives everything it missed from storage before
live events resume, so no event is lost across a dropped connection.

Only conclusions travel on the wire: summaries, commands, results, artifact ids
and short justifications. Raw model reasoning is never streamed.
"""

import asyncio
import json
from collections.abc import AsyncGenerator, AsyncIterator
from uuid import UUID

from code_conductor.api.dependencies import AppState
from code_conductor.api.schemas import EventView
from code_conductor.domain.enums import TERMINAL_EVENT_TYPES
from code_conductor.domain.events import WorkflowEvent

HEARTBEAT_SECONDS = 15.0
REPLAY_PAGE_SIZE = 500


def format_event(event: WorkflowEvent) -> str:
    """Render one event in the SSE wire format."""
    payload = EventView.of(event).model_dump(mode="json")

    return (
        f"id: {event.sequence}\n"
        f"event: {event.event_type.value}\n"
        f"data: {json.dumps(payload, separators=(',', ':'))}\n\n"
    )


def heartbeat() -> str:
    """A comment frame: keeps proxies from closing an idle connection."""
    return ": heartbeat\n\n"


def parse_cursor(last_event_id: str | None, after: int | None) -> int:
    """Resolve the sequence a client wants to resume from."""
    if after is not None and after >= 0:
        return after

    if last_event_id:
        try:
            value = int(last_event_id.strip())
        except ValueError:
            return 0

        return max(value, 0)

    return 0


async def event_stream(
    state: AppState,
    workflow_id: UUID,
    *,
    cursor: int = 0,
    heartbeat_seconds: float = HEARTBEAT_SECONDS,
) -> AsyncIterator[str]:
    """Replay persisted events from `cursor`, then follow live ones."""
    # Subscribe before replaying so an event produced during the replay is
    # buffered rather than lost in the gap between the two.
    subscription: AsyncGenerator[WorkflowEvent, None] = state.broker.subscribe(
        workflow_id
    )
    delivered = cursor
    terminal = False

    try:
        while True:
            async with state.database.unit_of_work() as uow:
                page = await uow.repositories.events.list_for(
                    workflow_id,
                    after_sequence=delivered,
                    limit=REPLAY_PAGE_SIZE,
                )

            if not page:
                break

            for event in page:
                delivered = event.sequence
                yield format_event(event)

                if event.event_type in TERMINAL_EVENT_TYPES:
                    terminal = True

            if terminal:
                return

        while True:
            try:
                event = await asyncio.wait_for(
                    subscription.__anext__(),
                    timeout=heartbeat_seconds,
                )
            except TimeoutError:
                yield heartbeat()
                continue
            except StopAsyncIteration:  # pragma: no cover - broker closed
                return

            # A live event may repeat one already replayed; sequence is the
            # authority on what the client has seen.
            if event.sequence <= delivered:
                continue

            delivered = event.sequence
            yield format_event(event)

            if event.event_type in TERMINAL_EVENT_TYPES:
                return
    finally:
        await subscription.aclose()
