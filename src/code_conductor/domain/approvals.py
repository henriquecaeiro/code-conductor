from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import Field, field_validator

from code_conductor.domain.base import DomainModel
from code_conductor.domain.enums import (
    ApprovalDecision,
    ApprovalType,
    WorkflowStage,
)


def utc_now() -> datetime:
    return datetime.now(UTC)


class ApprovalRequest(DomainModel):
    approval_id: UUID = Field(
        default_factory=uuid4,
    )
    workflow_id: UUID
    approval_type: ApprovalType
    stage: WorkflowStage
    requested_at: datetime = Field(
        default_factory=utc_now,
    )
    message: str = Field(
        min_length=1,
        max_length=1_000,
    )
    artifact_ids: tuple[str, ...] = Field(
        default_factory=tuple,
    )

    @field_validator("requested_at")
    @classmethod
    def validate_requested_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Approval request timestamps must include a timezone.")

        return value


class ApprovalRecord(DomainModel):
    approval_id: UUID
    workflow_id: UUID
    approval_type: ApprovalType
    decision: ApprovalDecision
    decided_at: datetime = Field(
        default_factory=utc_now,
    )
    decided_by: str = Field(
        default="human",
        min_length=1,
        max_length=200,
    )
    comment: str | None = Field(
        default=None,
        min_length=1,
        max_length=2_000,
    )

    @field_validator("decided_at")
    @classmethod
    def validate_decided_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Approval decision timestamps must include a timezone.")

        return value
