from datetime import UTC, datetime
from typing import Self
from uuid import UUID, uuid4

from pydantic import Field, field_validator, model_validator

from code_conductor.domain.approvals import (
    ApprovalRecord,
    ApprovalRequest,
)
from code_conductor.domain.artifacts import ArtifactReference
from code_conductor.domain.base import DomainModel
from code_conductor.domain.enums import (
    ReviewVerdict,
    WorkflowStage,
    WorkflowStatus,
)
from code_conductor.domain.implementation import ImplementationReport
from code_conductor.domain.investigation import InvestigationReport
from code_conductor.domain.review import ReviewReport
from code_conductor.domain.specification import TaskSpecification
from code_conductor.domain.summary import FinalSummary
from code_conductor.domain.validation import find_duplicates


def utc_now() -> datetime:
    return datetime.now(UTC)


class WorkflowState(DomainModel):
    workflow_id: UUID = Field(
        default_factory=uuid4,
    )
    status: WorkflowStatus = WorkflowStatus.CREATED
    current_stage: WorkflowStage = WorkflowStage.PRODUCT_OWNER
    attempt: int = Field(
        default=1,
        ge=1,
    )
    max_attempts: int = Field(
        default=3,
        ge=1,
        le=10,
    )

    task_specification: TaskSpecification | None = None
    investigation_report: InvestigationReport | None = None
    implementation_report: ImplementationReport | None = None
    review_report: ReviewReport | None = None
    final_summary: FinalSummary | None = None

    pending_approval: ApprovalRequest | None = None
    approval_history: tuple[ApprovalRecord, ...] = Field(
        default_factory=tuple,
    )
    artifacts: tuple[ArtifactReference, ...] = Field(
        default_factory=tuple,
    )

    event_sequence: int = Field(
        default=0,
        ge=0,
    )
    escalation_reason: str | None = Field(
        default=None,
        min_length=1,
        max_length=2_000,
    )
    last_error: str | None = Field(
        default=None,
        min_length=1,
        max_length=2_000,
    )

    created_at: datetime = Field(
        default_factory=utc_now,
    )
    updated_at: datetime = Field(
        default_factory=utc_now,
    )

    @field_validator("created_at", "updated_at")
    @classmethod
    def validate_timestamps(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Workflow state timestamps must include a timezone.")

        return value

    @model_validator(mode="after")
    def validate_state_consistency(self) -> Self:
        if self.updated_at < self.created_at:
            raise ValueError(
                "Workflow state updated_at cannot be earlier than created_at."
            )

        if self.attempt > self.max_attempts:
            raise ValueError("Workflow attempt cannot exceed max_attempts.")

        self._validate_pending_approval()
        self._validate_approval_history()
        self._validate_artifacts()
        self._validate_stage_requirements()
        self._validate_report_attempts()
        self._validate_final_summary()
        self._validate_terminal_statuses()

        return self

    def _validate_pending_approval(self) -> None:
        if (
            self.status is WorkflowStatus.WAITING_APPROVAL
            and self.pending_approval is None
        ):
            raise ValueError(
                "A workflow waiting for approval must contain a pending approval."
            )

        if (
            self.status is not WorkflowStatus.WAITING_APPROVAL
            and self.pending_approval is not None
        ):
            raise ValueError(
                "Only a workflow waiting for approval may contain a pending approval."
            )

        if self.pending_approval is None:
            return

        if self.pending_approval.workflow_id != self.workflow_id:
            raise ValueError("Pending approval must belong to the same workflow.")

        if self.pending_approval.stage is not self.current_stage:
            raise ValueError(
                "Pending approval stage must match the current workflow stage."
            )

        decided_approval_ids = {record.approval_id for record in self.approval_history}

        if self.pending_approval.approval_id in decided_approval_ids:
            raise ValueError(
                "A pending approval cannot already exist in the approval history."
            )

    def _validate_approval_history(self) -> None:
        approval_ids = tuple(record.approval_id.hex for record in self.approval_history)

        duplicate_approval_ids = find_duplicates(approval_ids)

        if duplicate_approval_ids:
            formatted_ids = ", ".join(duplicate_approval_ids)
            raise ValueError(f"Duplicate approval record IDs: {formatted_ids}.")

        for record in self.approval_history:
            if record.workflow_id != self.workflow_id:
                raise ValueError("Approval records must belong to the same workflow.")

    def _validate_artifacts(self) -> None:
        artifact_ids = tuple(artifact.artifact_id for artifact in self.artifacts)

        duplicate_artifact_ids = find_duplicates(artifact_ids)

        if duplicate_artifact_ids:
            formatted_ids = ", ".join(duplicate_artifact_ids)
            raise ValueError(f"Duplicate workflow artifact IDs: {formatted_ids}.")

        for artifact in self.artifacts:
            if artifact.workflow_id != self.workflow_id:
                raise ValueError("Artifacts must belong to the same workflow.")

    def _validate_stage_requirements(self) -> None:
        stages_requiring_specification = {
            WorkflowStage.INVESTIGATION,
            WorkflowStage.IMPLEMENTATION,
            WorkflowStage.REVIEW,
            WorkflowStage.FINAL_SUMMARY,
        }

        if (
            self.current_stage in stages_requiring_specification
            and self.task_specification is None
        ):
            raise ValueError(
                f"Workflow stage {self.current_stage.value} requires "
                "a task specification."
            )

        stages_requiring_investigation = {
            WorkflowStage.IMPLEMENTATION,
            WorkflowStage.REVIEW,
            WorkflowStage.FINAL_SUMMARY,
        }

        if (
            self.current_stage in stages_requiring_investigation
            and self.investigation_report is None
        ):
            raise ValueError(
                f"Workflow stage {self.current_stage.value} requires "
                "an investigation report."
            )

        stages_requiring_implementation = {
            WorkflowStage.REVIEW,
            WorkflowStage.FINAL_SUMMARY,
        }

        if (
            self.current_stage in stages_requiring_implementation
            and self.implementation_report is None
        ):
            raise ValueError(
                f"Workflow stage {self.current_stage.value} requires "
                "an implementation report."
            )

        if self.current_stage is WorkflowStage.FINAL_SUMMARY:
            if self.review_report is None:
                raise ValueError("The final summary stage requires a review report.")

            if self.review_report.verdict is not ReviewVerdict.APPROVED:
                raise ValueError("The final summary stage requires an approved review.")

    def _validate_report_attempts(self) -> None:
        if self.implementation_report is not None:
            if self.implementation_report.attempt > self.attempt:
                raise ValueError(
                    "Implementation report attempt cannot be greater "
                    "than the workflow attempt."
                )

        if self.review_report is not None:
            if self.implementation_report is None:
                raise ValueError("A review report requires an implementation report.")

            if (
                self.review_report.implementation_attempt
                != self.implementation_report.attempt
            ):
                raise ValueError(
                    "Review report attempt must match the reviewed "
                    "implementation attempt."
                )

        if self.current_stage in {
            WorkflowStage.REVIEW,
            WorkflowStage.FINAL_SUMMARY,
        }:
            if (
                self.implementation_report is not None
                and self.implementation_report.attempt != self.attempt
            ):
                raise ValueError(
                    "The implementation report must match the current "
                    "workflow attempt during review or final summary."
                )

    def _validate_final_summary(self) -> None:
        if self.final_summary is None:
            return

        if self.current_stage is not WorkflowStage.FINAL_SUMMARY:
            raise ValueError(
                "A final summary may only exist in the final summary stage."
            )

        if self.final_summary.implementation_attempt != self.attempt:
            raise ValueError(
                "Final summary implementation attempt must match "
                "the current workflow attempt."
            )

        available_artifact_ids = {artifact.artifact_id for artifact in self.artifacts}

        unknown_artifact_ids = sorted(
            set(self.final_summary.artifact_ids) - available_artifact_ids
        )

        if unknown_artifact_ids:
            formatted_ids = ", ".join(unknown_artifact_ids)
            raise ValueError(
                "Final summary references unknown workflow artifact "
                f"IDs: {formatted_ids}."
            )

    def _validate_terminal_statuses(self) -> None:
        if self.status is WorkflowStatus.COMPLETED:
            if self.current_stage is not WorkflowStage.FINAL_SUMMARY:
                raise ValueError(
                    "A completed workflow must be in the final summary stage."
                )

            if self.review_report is None:
                raise ValueError("A completed workflow requires a review report.")

            if self.review_report.verdict is not ReviewVerdict.APPROVED:
                raise ValueError("A completed workflow requires an approved review.")

            if self.final_summary is None:
                raise ValueError("A completed workflow requires a final summary.")

        if self.status is WorkflowStatus.ESCALATION_REQUIRED:
            if self.escalation_reason is None:
                raise ValueError(
                    "A workflow requiring escalation must include an escalation reason."
                )
        elif self.escalation_reason is not None:
            raise ValueError(
                "Only a workflow requiring escalation may contain an escalation reason."
            )

        if self.status is WorkflowStatus.FAILED and self.last_error is None:
            raise ValueError("A failed workflow must include a last error.")
