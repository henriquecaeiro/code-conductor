from datetime import datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from code_conductor.domain.enums import (
    AgentRole,
    EventSourceType,
    WorkflowEventType,
    WorkflowStage,
)
from code_conductor.domain.events import WorkflowEvent


def test_agent_workflow_event_contains_operational_data() -> None:
    workflow_id = uuid4()

    event = WorkflowEvent(
        workflow_id=workflow_id,
        sequence=3,
        event_type=WorkflowEventType.ARTIFACT_CREATED,
        source=EventSourceType.AGENT,
        agent_role=AgentRole.PRODUCT_OWNER,
        stage=WorkflowStage.PRODUCT_OWNER,
        message="Task specification created.",
        data={
            "attempt": 1,
            "validated": True,
        },
        artifact_ids=("artifact-specification-001",),
    )

    assert event.workflow_id == workflow_id
    assert event.sequence == 3
    assert event.agent_role is AgentRole.PRODUCT_OWNER
    assert event.occurred_at.utcoffset() is not None

    payload = event.model_dump(mode="json")

    assert payload["event_type"] == "artifact_created"
    assert payload["source"] == "agent"
    assert payload["agent_role"] == "product_owner"


def test_agent_event_requires_agent_role() -> None:
    with pytest.raises(
        ValidationError,
        match="must include an agent role",
    ):
        WorkflowEvent(
            workflow_id=uuid4(),
            sequence=1,
            event_type=WorkflowEventType.STAGE_STARTED,
            source=EventSourceType.AGENT,
            stage=WorkflowStage.INVESTIGATION,
            message="Investigation started.",
        )


def test_non_agent_event_rejects_agent_role() -> None:
    with pytest.raises(
        ValidationError,
        match="Only agent events may include an agent role",
    ):
        WorkflowEvent(
            workflow_id=uuid4(),
            sequence=1,
            event_type=WorkflowEventType.WORKFLOW_STARTED,
            source=EventSourceType.SYSTEM,
            agent_role=AgentRole.PRODUCT_OWNER,
            message="Workflow started.",
        )


def test_workflow_event_requires_timezone_aware_timestamp() -> None:
    with pytest.raises(
        ValidationError,
        match="must include a timezone",
    ):
        WorkflowEvent(
            workflow_id=uuid4(),
            sequence=1,
            event_type=WorkflowEventType.WORKFLOW_STARTED,
            occurred_at=datetime(2026, 7, 21, 10, 30),
            source=EventSourceType.SYSTEM,
            message="Workflow started.",
        )


def test_workflow_event_requires_positive_sequence() -> None:
    with pytest.raises(ValidationError):
        WorkflowEvent(
            workflow_id=uuid4(),
            sequence=0,
            event_type=WorkflowEventType.WORKFLOW_STARTED,
            source=EventSourceType.SYSTEM,
            message="Workflow started.",
        )
