"""Server-Sent Events for a run.

The stream is resumable. A client reconnects with `Last-Event-ID` (or the
`after` query parameter) and receives everything it missed from storage before
live events resume, so no event is lost across a dropped connection.

The live feed is a hint, not the source of truth. Whenever a gap appears — a
slow client overflowing its queue, or a sequence arriving out of order — the
missing range is read back from storage before it is sent on.

Only conclusions travel on the wire: summaries, commands, results, artifact ids
and short justifications. Raw model reasoning is never streamed.
"""

import json
from collections.abc import AsyncGenerator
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


async def _drain(
    state: AppState,
    workflow_id: UUID,
    *,
    after: int,
) -> list[WorkflowEvent]:
    """Read every stored event past a cursor."""
    collected: list[WorkflowEvent] = []
    cursor = after

    while True:
        async with state.database.unit_of_work() as uow:
            page = await uow.repositories.events.list_for(
                workflow_id,
                after_sequence=cursor,
                limit=REPLAY_PAGE_SIZE,
            )

        if not page:
            return collected

        collected.extend(page)
        cursor = page[-1].sequence


async def event_stream(
    state: AppState,
    workflow_id: UUID,
    *,
    cursor: int = 0,
    heartbeat_seconds: float = HEARTBEAT_SECONDS,
) -> AsyncGenerator[str, None]:
    """Replay persisted events from `cursor`, then follow live ones."""
    # Subscribe before replaying so an event produced during the replay is
    # buffered rather than lost in the gap between the two.
    subscription = state.broker.subscribe(workflow_id)
    delivered = cursor

    try:
        for event in await _drain(state, workflow_id, after=delivered):
            delivered = event.sequence
            yield format_event(event)

            if event.event_type in TERMINAL_EVENT_TYPES:
                return

        while True:
            received = await subscription.next_event(timeout=heartbeat_seconds)

            if received is None:
                yield heartbeat()
                continue

            # A live event may repeat one already replayed; sequence is the
            # authority on what the client has seen.
            if received.sequence <= delivered:
                continue

            # A gap means the queue overflowed or events arrived out of order.
            # Storage, not the live feed, decides what the client missed.
            if subscription.dropped or received.sequence > delivered + 1:
                subscription.dropped = False

                for missed in await _drain(state, workflow_id, after=delivered):
                    delivered = missed.sequence
                    yield format_event(missed)

                    if missed.event_type in TERMINAL_EVENT_TYPES:
                        return

                continue

            delivered = received.sequence
            yield format_event(received)

            if received.event_type in TERMINAL_EVENT_TYPES:
                return
    finally:
        subscription.close()
