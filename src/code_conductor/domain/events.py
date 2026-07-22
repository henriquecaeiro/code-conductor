from datetime import UTC, datetime
from typing import Self
from uuid import UUID, uuid4

from pydantic import Field, JsonValue, field_validator, model_validator

from code_conductor.domain.base import DomainModel
from code_conductor.domain.enums import (
    AgentRole,
    EventSourceType,
    WorkflowEventType,
    WorkflowStage,
)


def utc_now() -> datetime:
    return datetime.now(UTC)


class WorkflowEvent(DomainModel):
    event_id: UUID = Field(
        default_factory=uuid4,
    )
    workflow_id: UUID
    sequence: int = Field(
        ge=1,
    )
    event_type: WorkflowEventType
    occurred_at: datetime = Field(
        default_factory=utc_now,
    )
    source: EventSourceType
    agent_role: AgentRole | None = None
    stage: WorkflowStage | None = None
    message: str = Field(
        min_length=1,
        max_length=1_000,
    )
    data: dict[str, JsonValue] = Field(
        default_factory=dict,
    )
    artifact_ids: tuple[str, ...] = Field(
        default_factory=tuple,
    )

    @field_validator("occurred_at")
    @classmethod
    def validate_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Workflow event timestamps must include a timezone.")

        return value

    @model_validator(mode="after")
    def validate_source(self) -> Self:
        if self.source is EventSourceType.AGENT and self.agent_role is None:
            raise ValueError("An agent event must include an agent role.")

        if self.source is not EventSourceType.AGENT and self.agent_role is not None:
            raise ValueError("Only agent events may include an agent role.")

        return self
