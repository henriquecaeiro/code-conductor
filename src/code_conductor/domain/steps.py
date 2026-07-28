from datetime import UTC, datetime
from typing import Self
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from code_conductor.domain.base import DomainModel
from code_conductor.domain.enums import (
    AgentRole,
    ErrorCode,
    ExecutionMode,
    ModelTier,
    ProviderName,
    ReasoningEffort,
    StepStatus,
    WorkflowStage,
)


def utc_now() -> datetime:
    return datetime.now(UTC)


class StepRecord(DomainModel):
    """One agent execution inside a run.

    A step is what an operator watches: which role ran, on which provider and
    model, why that provider was chosen, how long it took and how it ended.
    """

    step_id: UUID = Field(
        default_factory=uuid4,
    )
    workflow_id: UUID
    stage: WorkflowStage
    role: AgentRole
    attempt: int = Field(
        default=1,
        ge=1,
    )
    status: StepStatus = StepStatus.PENDING

    provider: ProviderName | None = None
    model: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )
    tier: ModelTier | None = None
    routing_reason: str | None = Field(
        default=None,
        min_length=1,
        max_length=500,
    )
    execution_mode: ExecutionMode = ExecutionMode.AUTOMATIC
    requested_effort: ReasoningEffort = ReasoningEffort.AUTOMATIC
    effective_effort: ReasoningEffort = ReasoningEffort.AUTOMATIC
    session_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )

    started_at: datetime = Field(
        default_factory=utc_now,
    )
    finished_at: datetime | None = None
    duration_ms: int = Field(
        default=0,
        ge=0,
    )

    error_code: ErrorCode | None = None
    error_message: str | None = Field(
        default=None,
        min_length=1,
        max_length=2_000,
    )

    @model_validator(mode="after")
    def validate_outcome(self) -> Self:
        if self.status is StepStatus.FAILED and self.error_code is None:
            raise ValueError("A failed step must carry an error code.")

        if self.status is StepStatus.COMPLETED and self.error_code is not None:
            raise ValueError("A completed step cannot carry an error code.")

        if self.finished_at is not None and self.finished_at < self.started_at:
            raise ValueError("A step cannot finish before it started.")

        return self

    @property
    def is_terminal(self) -> bool:
        """Report whether this step will not change again."""
        return self.status in {
            StepStatus.COMPLETED,
            StepStatus.FAILED,
            StepStatus.CANCELLED,
        }
