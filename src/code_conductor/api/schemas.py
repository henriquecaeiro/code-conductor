"""HTTP payloads.

These are separate from the domain contracts on purpose: the wire format may
evolve for clients without loosening the invariants the domain enforces.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from code_conductor.domain.artifacts import ArtifactReference
from code_conductor.domain.enums import (
    AgentRole,
    ApprovalStatus,
    ApprovalType,
    ArtifactType,
    ErrorCode,
    ExecutionMode,
    ModelTier,
    ProviderName,
    ReasoningEffort,
    StepStatus,
    WorkflowEventType,
    WorkflowStage,
    WorkflowStatus,
)
from code_conductor.domain.events import WorkflowEvent
from code_conductor.domain.runtime import ExecutionConfiguration, RunStageProfile
from code_conductor.domain.state import WorkflowState
from code_conductor.domain.steps import StepRecord
from code_conductor.persistence.models import ApprovalRow, UsageRow


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid", protected_namespaces=())


class ErrorResponse(ApiModel):
    """The single error shape every failing endpoint returns."""

    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class CreateRunRequest(ApiModel):
    user_request: str = Field(min_length=5, max_length=5_000)
    repository_path: str | None = Field(default=None, max_length=1_000)
    max_attempts: int = Field(default=3, ge=1, le=10)
    # Runs start automatically; a client that wants to inspect the plan first
    # can create the run paused and call resume when ready.
    autostart: bool = True
    execution_configuration: ExecutionConfiguration = Field(
        default_factory=ExecutionConfiguration
    )


class UpdateExecutionConfigurationRequest(ApiModel):
    execution_configuration: ExecutionConfiguration


class RunExecutionConfigurationView(ApiModel):
    mode: ExecutionMode
    stage_profiles: tuple[RunStageProfile, ...]


class RunSummary(ApiModel):
    run_id: UUID
    status: WorkflowStatus
    current_stage: WorkflowStage
    attempt: int
    max_attempts: int
    created_at: datetime
    updated_at: datetime

    @classmethod
    def of(cls, state: WorkflowState) -> "RunSummary":
        return cls(
            run_id=state.workflow_id,
            status=state.status,
            current_stage=state.current_stage,
            attempt=state.attempt,
            max_attempts=state.max_attempts,
            created_at=state.created_at,
            updated_at=state.updated_at,
        )


class PendingApproval(ApiModel):
    approval_id: UUID
    approval_type: ApprovalType
    stage: WorkflowStage
    message: str
    artifact_ids: tuple[str, ...]
    requested_at: datetime


class RunDetail(RunSummary):
    user_request: str
    task_specification: dict[str, Any] | None = None
    investigation_report: dict[str, Any] | None = None
    implementation_report: dict[str, Any] | None = None
    review_report: dict[str, Any] | None = None
    final_summary: dict[str, Any] | None = None
    pending_approval: PendingApproval | None = None
    escalation_reason: str | None = None
    last_error: str | None = None
    repository_path: str | None = None
    base_branch: str | None = None
    task_branch: str | None = None
    worktree_path: str | None = None
    commit_sha: str | None = None
    execution_configuration: RunExecutionConfigurationView | None = None

    @classmethod
    def build(
        cls,
        state: WorkflowState,
        *,
        user_request: str,
        git_context: dict[str, str | None],
        execution_configuration: RunExecutionConfigurationView | None = None,
    ) -> "RunDetail":
        pending = state.pending_approval

        return cls(
            **RunSummary.of(state).model_dump(),
            user_request=user_request,
            task_specification=_dump(state.task_specification),
            investigation_report=_dump(state.investigation_report),
            implementation_report=_dump(state.implementation_report),
            review_report=_dump(state.review_report),
            final_summary=_dump(state.final_summary),
            pending_approval=(
                None
                if pending is None
                else PendingApproval(
                    approval_id=pending.approval_id,
                    approval_type=pending.approval_type,
                    stage=pending.stage,
                    message=pending.message,
                    artifact_ids=pending.artifact_ids,
                    requested_at=pending.requested_at,
                )
            ),
            escalation_reason=state.escalation_reason,
            last_error=state.last_error,
            execution_configuration=execution_configuration,
            **git_context,  # type: ignore[arg-type]
        )


def _dump(model: Any | None) -> dict[str, Any] | None:
    return None if model is None else dict(model.model_dump(mode="json"))


class StepView(ApiModel):
    """What an operator watches: who ran, where, and how it ended."""

    step_id: UUID
    stage: WorkflowStage
    role: AgentRole
    attempt: int
    status: StepStatus
    provider: ProviderName | None
    model: str | None
    tier: ModelTier | None
    routing_reason: str | None
    execution_mode: ExecutionMode
    requested_effort: ReasoningEffort
    effective_effort: ReasoningEffort
    session_id: str | None
    duration_ms: int
    started_at: datetime
    finished_at: datetime | None
    error_code: ErrorCode | None
    error_message: str | None

    @classmethod
    def of(cls, step: StepRecord) -> "StepView":
        payload = step.model_dump()
        # The run id is already in the URL; repeating it on every step is noise.
        payload.pop("workflow_id", None)

        return cls(**payload)


class RunState(ApiModel):
    run_id: UUID
    status: WorkflowStatus
    current_stage: WorkflowStage
    attempt: int
    max_attempts: int
    active_step: StepView | None
    steps: tuple[StepView, ...]
    pending_approval: PendingApproval | None


class EventView(ApiModel):
    sequence: int
    event_id: UUID
    event_type: WorkflowEventType
    stage: WorkflowStage | None
    agent_role: AgentRole | None
    message: str
    data: dict[str, Any]
    artifact_ids: tuple[str, ...]
    occurred_at: datetime

    @classmethod
    def of(cls, event: WorkflowEvent) -> "EventView":
        return cls(
            sequence=event.sequence,
            event_id=event.event_id,
            event_type=event.event_type,
            stage=event.stage,
            agent_role=event.agent_role,
            message=event.message,
            data=dict(event.data),
            artifact_ids=event.artifact_ids,
            occurred_at=event.occurred_at,
        )


class ArtifactView(ApiModel):
    artifact_id: str
    artifact_type: ArtifactType
    content_type: str
    size_bytes: int
    sha256: str | None
    agent_role: AgentRole | None
    created_at: datetime

    @classmethod
    def of(cls, artifact: ArtifactReference) -> "ArtifactView":
        return cls(
            artifact_id=artifact.artifact_id,
            artifact_type=artifact.artifact_type,
            content_type=artifact.content_type,
            size_bytes=artifact.size_bytes,
            sha256=artifact.sha256,
            agent_role=artifact.agent_role,
            created_at=artifact.created_at,
        )


class ApprovalView(ApiModel):
    approval_id: UUID
    run_id: UUID
    approval_type: ApprovalType
    stage: WorkflowStage
    status: ApprovalStatus
    message: str
    summary: str | None
    risks: tuple[str, ...]
    artifact_ids: tuple[str, ...]
    requested_at: datetime
    decided_by: str | None
    comment: str | None
    decided_at: datetime | None

    @classmethod
    def of(cls, row: ApprovalRow) -> "ApprovalView":
        return cls(
            approval_id=UUID(row.approval_id),
            run_id=UUID(row.workflow_id),
            approval_type=ApprovalType(row.approval_type),
            stage=WorkflowStage(row.stage),
            status=ApprovalStatus(row.status),
            message=row.message,
            summary=row.summary,
            risks=tuple(row.risks),
            artifact_ids=tuple(row.artifact_ids),
            requested_at=row.requested_at,
            decided_by=row.decided_by,
            comment=row.comment,
            decided_at=row.decided_at,
        )


class ApprovalDecisionRequest(ApiModel):
    decided_by: str = Field(default="human", min_length=1, max_length=200)
    comment: str | None = Field(default=None, max_length=2_000)


class UsageEntry(ApiModel):
    provider: ProviderName
    model: str
    tier: ModelTier | None
    succeeded: bool
    duration_ms: int
    input_tokens: int | None
    output_tokens: int | None
    cost_usd: float | None
    execution_mode: ExecutionMode
    requested_effort: ReasoningEffort
    effective_effort: ReasoningEffort

    @classmethod
    def of(cls, row: UsageRow) -> "UsageEntry":
        return cls(
            provider=ProviderName(row.provider),
            model=row.model,
            tier=ModelTier(row.tier) if row.tier else None,
            succeeded=bool(row.succeeded),
            duration_ms=row.duration_ms,
            input_tokens=row.input_tokens,
            output_tokens=row.output_tokens,
            cost_usd=row.cost_usd,
            execution_mode=ExecutionMode(row.execution_mode),
            requested_effort=ReasoningEffort(row.requested_effort),
            effective_effort=ReasoningEffort(row.effective_effort),
        )


class UsageReport(ApiModel):
    """What the run consumed, and the limits it is measured against.

    No provider exposes a reliable monetary balance for a subscription, so cost
    is reported only when a CLI actually returned one.
    """

    run_id: UUID
    provider_calls: int
    premium_calls: int
    failures: int
    maximum_provider_calls: int
    maximum_premium_calls: int
    total_input_tokens: int
    total_output_tokens: int
    total_duration_ms: int
    total_cost_usd: float | None
    entries: tuple[UsageEntry, ...]


class CancelRequest(ApiModel):
    reason: str = Field(default="Cancelled by the operator.", max_length=1_000)


class ProviderHealthView(ApiModel):
    provider: ProviderName
    installed: bool
    authenticated: bool
    version: str | None
    available_models: tuple[str, ...]
    limitations: tuple[str, ...]


class ReadinessResponse(ApiModel):
    status: str
    database: bool
    providers: tuple[ProviderHealthView, ...]
