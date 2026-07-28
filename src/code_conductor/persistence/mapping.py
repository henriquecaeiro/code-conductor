"""Explicit translation between ORM rows and domain contracts.

Keeping this mapping explicit is deliberate: the domain models are frozen and
validated, while rows are mutable storage. Nothing is shared between them, so a
column rename cannot silently change a contract.
"""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from code_conductor.domain.approvals import ApprovalRecord, ApprovalRequest
from code_conductor.domain.artifacts import ArtifactReference
from code_conductor.domain.enums import (
    AgentRole,
    ApprovalDecision,
    ApprovalStatus,
    ApprovalType,
    ArtifactType,
    ErrorCode,
    EventSourceType,
    ExecutionMode,
    ModelTier,
    ProviderName,
    ProviderSessionStatus,
    ReasoningEffort,
    StepStatus,
    WorkflowEventType,
    WorkflowStage,
    WorkflowStatus,
)
from code_conductor.domain.events import WorkflowEvent
from code_conductor.domain.implementation import ImplementationReport
from code_conductor.domain.investigation import InvestigationReport
from code_conductor.domain.providers import ProviderSession, ProviderUsage
from code_conductor.domain.review import ReviewReport
from code_conductor.domain.runtime import RunStageProfile
from code_conductor.domain.specification import TaskSpecification
from code_conductor.domain.state import WorkflowState
from code_conductor.domain.steps import StepRecord
from code_conductor.domain.summary import FinalSummary
from code_conductor.persistence.models import (
    ApprovalRow,
    ArtifactRow,
    EventRow,
    ProviderSessionRow,
    RunStageProfileRow,
    StepRow,
    UsageRow,
    WorkflowRow,
)


def _aware(value: datetime) -> datetime:
    """Restore the UTC marker SQLite drops when storing a timestamp."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)

    return value


def _dump(model: Any | None) -> dict[str, Any] | None:
    return None if model is None else dict(model.model_dump(mode="json"))


def workflow_to_row(
    state: WorkflowState, row: WorkflowRow | None = None
) -> WorkflowRow:
    """Write a workflow aggregate into a row, creating it when absent."""
    target = row or WorkflowRow(workflow_id=str(state.workflow_id))

    target.status = state.status.value
    target.current_stage = state.current_stage.value
    target.attempt = state.attempt
    target.max_attempts = state.max_attempts
    target.task_specification = _dump(state.task_specification)
    target.investigation_report = _dump(state.investigation_report)
    target.implementation_report = _dump(state.implementation_report)
    target.review_report = _dump(state.review_report)
    target.final_summary = _dump(state.final_summary)
    target.escalation_reason = state.escalation_reason
    target.last_error = state.last_error
    target.created_at = state.created_at
    target.updated_at = state.updated_at

    return target


def row_to_workflow(
    row: WorkflowRow,
    *,
    status: WorkflowStatus | None = None,
    current_stage: WorkflowStage | None = None,
    pending_approval: ApprovalRequest | None = None,
    approval_history: tuple[ApprovalRecord, ...] = (),
    artifacts: tuple[ArtifactReference, ...] = (),
    event_sequence: int = 0,
) -> WorkflowState:
    """Rebuild a workflow aggregate from its row and the tables around it.

    The aggregate spans several tables: a run paused at a gate is only valid
    while it still carries that gate, so the pending approval has to be
    restored with it rather than looked up separately.

    `status` and `current_stage` may be overridden by a caller that reconciled
    them. They are passed in rather than written back onto the row, so a read
    never persists a change.
    """
    return WorkflowState(
        pending_approval=pending_approval,
        approval_history=approval_history,
        artifacts=artifacts,
        event_sequence=event_sequence,
        workflow_id=UUID(row.workflow_id),
        status=status if status is not None else WorkflowStatus(row.status),
        current_stage=(
            current_stage
            if current_stage is not None
            else WorkflowStage(row.current_stage)
        ),
        attempt=row.attempt,
        max_attempts=row.max_attempts,
        task_specification=(
            TaskSpecification.model_validate(row.task_specification)
            if row.task_specification
            else None
        ),
        investigation_report=(
            InvestigationReport.model_validate(row.investigation_report)
            if row.investigation_report
            else None
        ),
        implementation_report=(
            ImplementationReport.model_validate(row.implementation_report)
            if row.implementation_report
            else None
        ),
        review_report=(
            ReviewReport.model_validate(row.review_report)
            if row.review_report
            else None
        ),
        final_summary=(
            FinalSummary.model_validate(row.final_summary)
            if row.final_summary
            else None
        ),
        escalation_reason=row.escalation_reason,
        last_error=row.last_error,
        created_at=_aware(row.created_at),
        updated_at=_aware(row.updated_at),
    )


def step_to_row(step: StepRecord) -> StepRow:
    return StepRow(
        step_id=str(step.step_id),
        workflow_id=str(step.workflow_id),
        stage=step.stage.value,
        role=step.role.value,
        attempt=step.attempt,
        status=step.status.value,
        provider=step.provider.value if step.provider else None,
        model=step.model,
        tier=step.tier.value if step.tier else None,
        routing_reason=step.routing_reason,
        execution_mode=step.execution_mode.value,
        requested_effort=step.requested_effort.value,
        effective_effort=step.effective_effort.value,
        session_id=step.session_id,
        started_at=step.started_at,
        finished_at=step.finished_at,
        duration_ms=step.duration_ms,
        error_code=step.error_code.value if step.error_code else None,
        error_message=step.error_message,
    )


def update_step_row(row: StepRow, step: StepRecord) -> StepRow:
    row.status = step.status.value
    row.provider = step.provider.value if step.provider else None
    row.model = step.model
    row.tier = step.tier.value if step.tier else None
    row.routing_reason = step.routing_reason
    row.execution_mode = step.execution_mode.value
    row.requested_effort = step.requested_effort.value
    row.effective_effort = step.effective_effort.value
    row.session_id = step.session_id
    row.finished_at = step.finished_at
    row.duration_ms = step.duration_ms
    row.error_code = step.error_code.value if step.error_code else None
    row.error_message = step.error_message

    return row


def row_to_step(row: StepRow) -> StepRecord:
    return StepRecord(
        step_id=UUID(row.step_id),
        workflow_id=UUID(row.workflow_id),
        stage=WorkflowStage(row.stage),
        role=AgentRole(row.role),
        attempt=row.attempt,
        status=StepStatus(row.status),
        provider=ProviderName(row.provider) if row.provider else None,
        model=row.model,
        tier=ModelTier(row.tier) if row.tier else None,
        routing_reason=row.routing_reason,
        execution_mode=ExecutionMode(row.execution_mode),
        requested_effort=ReasoningEffort(row.requested_effort),
        effective_effort=ReasoningEffort(row.effective_effort),
        session_id=row.session_id,
        started_at=_aware(row.started_at),
        finished_at=_aware(row.finished_at) if row.finished_at else None,
        duration_ms=row.duration_ms,
        error_code=ErrorCode(row.error_code) if row.error_code else None,
        error_message=row.error_message,
    )


def event_to_row(event: WorkflowEvent) -> EventRow:
    # `sequence` is assigned by the database, not carried in from the caller,
    # so the stream ordering has a single source of truth.
    return EventRow(
        event_id=str(event.event_id),
        workflow_id=str(event.workflow_id),
        event_type=event.event_type.value,
        stage=event.stage.value if event.stage else None,
        role=event.agent_role.value if event.agent_role else None,
        source=event.source.value,
        message=event.message,
        data=dict(event.data),
        artifact_ids=list(event.artifact_ids),
        occurred_at=event.occurred_at,
    )


def row_to_event(row: EventRow) -> WorkflowEvent:
    return WorkflowEvent(
        event_id=UUID(row.event_id),
        workflow_id=UUID(row.workflow_id),
        sequence=row.sequence,
        event_type=WorkflowEventType(row.event_type),
        stage=WorkflowStage(row.stage) if row.stage else None,
        agent_role=AgentRole(row.role) if row.role else None,
        source=EventSourceType(row.source),
        message=row.message,
        data=dict(row.data),
        artifact_ids=tuple(row.artifact_ids),
        occurred_at=_aware(row.occurred_at),
    )


def artifact_to_row(artifact: ArtifactReference) -> ArtifactRow:
    return ArtifactRow(
        artifact_id=artifact.artifact_id,
        workflow_id=str(artifact.workflow_id),
        artifact_type=artifact.artifact_type.value,
        created_by=artifact.created_by.value,
        agent_role=artifact.agent_role.value if artifact.agent_role else None,
        location=artifact.location,
        content_type=artifact.content_type,
        size_bytes=artifact.size_bytes,
        sha256=artifact.sha256,
        created_at=artifact.created_at,
        extra=dict(artifact.metadata),
    )


def row_to_artifact(row: ArtifactRow) -> ArtifactReference:
    return ArtifactReference(
        artifact_id=row.artifact_id,
        workflow_id=UUID(row.workflow_id),
        artifact_type=ArtifactType(row.artifact_type),
        created_by=EventSourceType(row.created_by),
        agent_role=AgentRole(row.agent_role) if row.agent_role else None,
        location=row.location,
        content_type=row.content_type,
        size_bytes=row.size_bytes,
        sha256=row.sha256,
        created_at=_aware(row.created_at),
        metadata=dict(row.extra),
    )


def approval_to_row(
    request: ApprovalRequest,
    *,
    summary: str | None = None,
    risks: tuple[str, ...] = (),
    step_id: UUID | None = None,
) -> ApprovalRow:
    return ApprovalRow(
        approval_id=str(request.approval_id),
        workflow_id=str(request.workflow_id),
        approval_type=request.approval_type.value,
        stage=request.stage.value,
        step_id=str(step_id) if step_id else None,
        status=ApprovalStatus.PENDING.value,
        message=request.message,
        summary=summary,
        risks=list(risks),
        artifact_ids=list(request.artifact_ids),
        requested_at=request.requested_at,
    )


def row_to_approval_request(row: ApprovalRow) -> ApprovalRequest:
    return ApprovalRequest(
        approval_id=UUID(row.approval_id),
        workflow_id=UUID(row.workflow_id),
        approval_type=ApprovalType(row.approval_type),
        stage=WorkflowStage(row.stage),
        requested_at=_aware(row.requested_at),
        message=row.message,
        artifact_ids=tuple(row.artifact_ids),
    )


def row_to_approval_record(row: ApprovalRow) -> ApprovalRecord | None:
    """Return the recorded decision, or None while the gate is still open."""
    if row.decision is None or row.decided_at is None:
        return None

    return ApprovalRecord(
        approval_id=UUID(row.approval_id),
        workflow_id=UUID(row.workflow_id),
        approval_type=ApprovalType(row.approval_type),
        decision=ApprovalDecision(row.decision),
        decided_at=_aware(row.decided_at),
        decided_by=row.decided_by or "human",
        comment=row.comment,
    )


def session_to_row(session: ProviderSession) -> ProviderSessionRow:
    return ProviderSessionRow(
        session_id=session.session_id,
        workflow_id=str(session.workflow_id),
        provider=session.provider.value,
        model=session.model,
        agent_role=session.agent_role.value,
        status=session.status.value,
        created_at=session.created_at,
        last_used_at=session.last_used_at,
        extra=dict(session.metadata),
    )


def row_to_session(row: ProviderSessionRow) -> ProviderSession:
    return ProviderSession(
        session_id=row.session_id,
        provider=ProviderName(row.provider),
        model=row.model,
        agent_role=AgentRole(row.agent_role),
        workflow_id=UUID(row.workflow_id),
        status=ProviderSessionStatus(row.status),
        created_at=_aware(row.created_at),
        last_used_at=_aware(row.last_used_at),
        metadata=dict(row.extra),
    )


def usage_to_row(
    usage: ProviderUsage,
    *,
    workflow_id: UUID,
    step_id: UUID | None,
    tier: ModelTier | None,
    succeeded: bool,
    created_at: datetime,
) -> UsageRow:
    return UsageRow(
        workflow_id=str(workflow_id),
        step_id=str(step_id) if step_id else None,
        provider=usage.provider.value,
        model=usage.model,
        tier=tier.value if tier else None,
        execution_mode=usage.execution_mode.value,
        requested_effort=usage.requested_effort.value,
        effective_effort=usage.effective_effort.value,
        succeeded=1 if succeeded else 0,
        duration_ms=usage.duration_ms,
        turns=usage.turns,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cached_input_tokens=usage.cached_input_tokens,
        reasoning_output_tokens=usage.reasoning_output_tokens,
        cost_usd=usage.cost_usd,
        created_at=created_at,
    )


def row_to_usage(row: UsageRow) -> ProviderUsage:
    return ProviderUsage(
        provider=ProviderName(row.provider),
        model=row.model,
        duration_ms=row.duration_ms,
        turns=row.turns,
        input_tokens=row.input_tokens,
        output_tokens=row.output_tokens,
        cached_input_tokens=row.cached_input_tokens,
        reasoning_output_tokens=row.reasoning_output_tokens,
        cost_usd=row.cost_usd,
        execution_mode=ExecutionMode(row.execution_mode),
        requested_effort=ReasoningEffort(row.requested_effort),
        effective_effort=ReasoningEffort(row.effective_effort),
    )


def stage_profile_to_row(
    workflow_id: UUID,
    profile: RunStageProfile,
    *,
    created_at: datetime,
) -> RunStageProfileRow:
    return RunStageProfileRow(
        workflow_id=str(workflow_id),
        stage=profile.stage.value,
        mode=profile.mode.value,
        requested_provider=(
            profile.requested_provider.value if profile.requested_provider else None
        ),
        requested_model=profile.requested_model,
        requested_effort=profile.requested_effort.value,
        effective_provider=(
            profile.effective_provider.value if profile.effective_provider else None
        ),
        effective_model=profile.effective_model,
        effective_effort=profile.effective_effort.value,
        created_at=created_at,
    )


def row_to_stage_profile(row: RunStageProfileRow) -> RunStageProfile:
    return RunStageProfile(
        stage=WorkflowStage(row.stage),
        mode=ExecutionMode(row.mode),
        requested_provider=(
            ProviderName(row.requested_provider) if row.requested_provider else None
        ),
        requested_model=row.requested_model,
        requested_effort=ReasoningEffort(row.requested_effort),
        effective_provider=(
            ProviderName(row.effective_provider) if row.effective_provider else None
        ),
        effective_model=row.effective_model,
        effective_effort=ReasoningEffort(row.effective_effort),
    )
