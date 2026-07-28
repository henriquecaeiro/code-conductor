"""Repositories.

Each repository owns one aggregate and returns domain contracts, never rows.
Callers therefore cannot accidentally mutate storage through a domain object.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from code_conductor.domain.approvals import ApprovalRecord, ApprovalRequest
from code_conductor.domain.artifacts import ArtifactReference
from code_conductor.domain.enums import (
    ApprovalDecision,
    ApprovalStatus,
    ApprovalType,
    ModelTier,
    ProviderName,
    ReasoningEffort,
    WorkflowStage,
    WorkflowStatus,
)
from code_conductor.domain.events import WorkflowEvent
from code_conductor.domain.providers import ProviderSession, ProviderUsage
from code_conductor.domain.runtime import RunStageProfile
from code_conductor.domain.state import WorkflowState
from code_conductor.domain.steps import StepRecord
from code_conductor.persistence import mapping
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

_TERMINAL_STATUSES = frozenset(
    {
        WorkflowStatus.COMPLETED,
        WorkflowStatus.FAILED,
        WorkflowStatus.CANCELLED,
    }
)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class WorkflowRepository:
    """Stores the run aggregate and the Git coordinates it works against."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def _row(self, workflow_id: UUID) -> WorkflowRow | None:
        return await self._session.get(WorkflowRow, str(workflow_id))

    async def _assemble(self, row: WorkflowRow) -> WorkflowState:
        """Rebuild the aggregate from every table that holds part of it."""
        workflow_id = UUID(row.workflow_id)
        approvals = ApprovalRepository(self._session)
        artifacts = ArtifactRepository(self._session)
        events = EventRepository(self._session)

        history = tuple(
            record
            for approval_row in await approvals.list_detailed(workflow_id)
            if (record := mapping.row_to_approval_record(approval_row)) is not None
        )

        pending = await approvals.pending_for(workflow_id)
        stage = WorkflowStage(row.current_stage)
        status = WorkflowStatus(row.status)

        # Reconciliation is computed locally and passed to the mapper. Writing
        # it back onto `row` would make a plain read persist a change when the
        # unit of work commits.
        #
        # The run row and its gate are written in one transaction, so they agree
        # by construction. Only two cases need reconciling, and neither may
        # invent a stage the run's own reports cannot support.
        if pending is not None and status in _TERMINAL_STATUSES:
            # Cancelling deliberately abandons an open gate: nobody will decide
            # it now, so it is not part of the aggregate any more.
            pending = None
        elif pending is not None and pending.stage is not stage:
            # A gate that does not belong to the stage the run is in describes
            # a transition this snapshot does not contain. Trust the run row and
            # drop the gate rather than fabricate the stage around it.
            pending = None
        elif pending is None and status is WorkflowStatus.WAITING_APPROVAL:
            # Nothing left to wait for.
            status = WorkflowStatus.RUNNING

        return mapping.row_to_workflow(
            row,
            status=status,
            current_stage=stage,
            pending_approval=pending,
            approval_history=history,
            artifacts=await artifacts.list_for(workflow_id),
            event_sequence=await events.last_sequence(workflow_id),
        )

    async def create(
        self,
        state: WorkflowState,
        *,
        user_request: str,
        repository_path: str | None = None,
    ) -> WorkflowState:
        row = mapping.workflow_to_row(state)
        row.user_request = user_request
        row.repository_path = repository_path

        self._session.add(row)
        await self._session.flush()

        # A write echoes back the aggregate it persisted. Assembling here would
        # read sibling tables the caller has not written yet.
        return state

    async def save(self, state: WorkflowState) -> WorkflowState:
        """Persist the current aggregate, refusing to create one implicitly."""
        row = await self._row(state.workflow_id)

        if row is None:
            raise WorkflowNotFoundError(state.workflow_id)

        mapping.workflow_to_row(state, row)
        row.updated_at = _utc_now()
        await self._session.flush()

        return state

    async def get(self, workflow_id: UUID) -> WorkflowState | None:
        row = await self._row(workflow_id)

        return None if row is None else await self._assemble(row)

    async def require(self, workflow_id: UUID) -> WorkflowState:
        state = await self.get(workflow_id)

        if state is None:
            raise WorkflowNotFoundError(workflow_id)

        return state

    async def list(
        self,
        *,
        status: WorkflowStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[WorkflowState, ...]:
        statement = select(WorkflowRow).order_by(WorkflowRow.created_at.desc())

        if status is not None:
            statement = statement.where(WorkflowRow.status == status.value)

        statement = statement.limit(limit).offset(offset)
        rows = (await self._session.execute(statement)).scalars().all()

        return tuple([await self._assemble(row) for row in rows])

    async def count(self, *, status: WorkflowStatus | None = None) -> int:
        statement = select(func.count()).select_from(WorkflowRow)

        if status is not None:
            statement = statement.where(WorkflowRow.status == status.value)

        return int((await self._session.execute(statement)).scalar_one())

    async def set_user_request(self, workflow_id: UUID, user_request: str) -> None:
        row = await self._row(workflow_id)

        if row is not None:
            row.user_request = user_request

    async def get_user_request(self, workflow_id: UUID) -> str:
        row = await self._row(workflow_id)

        if row is None:
            raise WorkflowNotFoundError(workflow_id)

        return row.user_request

    async def set_git_context(
        self,
        workflow_id: UUID,
        *,
        repository_path: str | None = None,
        base_branch: str | None = None,
        task_branch: str | None = None,
        worktree_path: str | None = None,
        commit_sha: str | None = None,
    ) -> None:
        """Record where the run works, so a resume can find it again."""
        row = await self._row(workflow_id)

        if row is None:
            raise WorkflowNotFoundError(workflow_id)

        if repository_path is not None:
            row.repository_path = repository_path
        if base_branch is not None:
            row.base_branch = base_branch
        if task_branch is not None:
            row.task_branch = task_branch
        if worktree_path is not None:
            row.worktree_path = worktree_path
        if commit_sha is not None:
            row.commit_sha = commit_sha

        await self._session.flush()

    async def git_context(self, workflow_id: UUID) -> dict[str, str | None]:
        row = await self._row(workflow_id)

        if row is None:
            raise WorkflowNotFoundError(workflow_id)

        return {
            "repository_path": row.repository_path,
            "base_branch": row.base_branch,
            "task_branch": row.task_branch,
            "worktree_path": row.worktree_path,
            "commit_sha": row.commit_sha,
        }

    async def mark_cancelled(self, workflow_id: UUID, *, reason: str) -> None:
        row = await self._row(workflow_id)

        if row is None:
            raise WorkflowNotFoundError(workflow_id)

        row.cancel_reason = reason
        row.finished_at = _utc_now()
        await self._session.flush()

    async def mark_started(self, workflow_id: UUID) -> None:
        row = await self._row(workflow_id)

        if row is not None and row.started_at is None:
            row.started_at = _utc_now()

    async def mark_finished(self, workflow_id: UUID) -> None:
        row = await self._row(workflow_id)

        if row is not None:
            row.finished_at = _utc_now()


class WorkflowNotFoundError(LookupError):
    """Raised when a run id does not exist."""

    def __init__(self, workflow_id: UUID) -> None:
        super().__init__(f"Workflow {workflow_id} was not found.")
        self.workflow_id = workflow_id


class StepRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, step: StepRecord) -> StepRecord:
        self._session.add(mapping.step_to_row(step))
        await self._session.flush()

        return step

    async def update(self, step: StepRecord) -> StepRecord:
        row = await self._session.get(StepRow, str(step.step_id))

        if row is None:
            return await self.add(step)

        mapping.update_step_row(row, step)
        await self._session.flush()

        return mapping.row_to_step(row)

    async def get(self, step_id: UUID) -> StepRecord | None:
        row = await self._session.get(StepRow, str(step_id))

        return None if row is None else mapping.row_to_step(row)

    async def list_for(self, workflow_id: UUID) -> tuple[StepRecord, ...]:
        statement = (
            select(StepRow)
            .where(StepRow.workflow_id == str(workflow_id))
            .order_by(StepRow.started_at, StepRow.step_id)
        )
        rows = (await self._session.execute(statement)).scalars().all()

        return tuple(mapping.row_to_step(row) for row in rows)

    async def current(self, workflow_id: UUID) -> StepRecord | None:
        """Return the step a run is executing right now, if any."""
        statement = (
            select(StepRow)
            .where(
                StepRow.workflow_id == str(workflow_id),
                StepRow.status == "running",
            )
            .order_by(StepRow.started_at.desc())
            .limit(1)
        )
        row = (await self._session.execute(statement)).scalars().first()

        return None if row is None else mapping.row_to_step(row)


class EventRepository:
    """Append-only event log; `sequence` is the SSE resume cursor."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def append(self, event: WorkflowEvent) -> WorkflowEvent:
        row = mapping.event_to_row(event)

        self._session.add(row)
        await self._session.flush()

        return mapping.row_to_event(row)

    async def list_for(
        self,
        workflow_id: UUID,
        *,
        after_sequence: int = 0,
        limit: int = 500,
    ) -> tuple[WorkflowEvent, ...]:
        statement = (
            select(EventRow)
            .where(
                EventRow.workflow_id == str(workflow_id),
                EventRow.sequence > after_sequence,
            )
            .order_by(EventRow.sequence)
            .limit(limit)
        )
        rows = (await self._session.execute(statement)).scalars().all()

        return tuple(mapping.row_to_event(row) for row in rows)

    async def last_sequence(self, workflow_id: UUID) -> int:
        statement = select(func.max(EventRow.sequence)).where(
            EventRow.workflow_id == str(workflow_id)
        )
        value = (await self._session.execute(statement)).scalar()

        return int(value or 0)


class ArtifactRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, artifact: ArtifactReference) -> ArtifactReference:
        self._session.add(mapping.artifact_to_row(artifact))
        await self._session.flush()

        return artifact

    async def get(self, artifact_id: str) -> ArtifactReference | None:
        row = await self._session.get(ArtifactRow, artifact_id)

        return None if row is None else mapping.row_to_artifact(row)

    async def list_for(self, workflow_id: UUID) -> tuple[ArtifactReference, ...]:
        statement = (
            select(ArtifactRow)
            .where(ArtifactRow.workflow_id == str(workflow_id))
            .order_by(ArtifactRow.created_at, ArtifactRow.artifact_id)
        )
        rows = (await self._session.execute(statement)).scalars().all()

        return tuple(mapping.row_to_artifact(row) for row in rows)


class ApprovalRepository:
    """Approval gates. A row without a decision is an open gate."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def request(
        self,
        approval: ApprovalRequest,
        *,
        summary: str | None = None,
        risks: tuple[str, ...] = (),
        step_id: UUID | None = None,
    ) -> ApprovalRequest:
        self._session.add(
            mapping.approval_to_row(
                approval,
                summary=summary,
                risks=risks,
                step_id=step_id,
            )
        )
        await self._session.flush()

        return approval

    async def decide(
        self,
        approval_id: UUID,
        *,
        decision: ApprovalDecision,
        decided_by: str,
        comment: str | None = None,
    ) -> ApprovalRecord:
        row = await self._session.get(ApprovalRow, str(approval_id))

        if row is None:
            raise ApprovalNotFoundError(approval_id)

        # A gate is decided once. Re-deciding would let a rejection be
        # overwritten by a later approval without any audit trail.
        if row.decision is not None:
            raise ApprovalAlreadyDecidedError(approval_id, row.decision)

        row.decision = decision.value
        row.status = (
            ApprovalStatus.APPROVED.value
            if decision is ApprovalDecision.APPROVED
            else ApprovalStatus.REJECTED.value
        )
        row.decided_by = decided_by
        row.comment = comment
        row.decided_at = _utc_now()
        await self._session.flush()

        record = mapping.row_to_approval_record(row)
        assert record is not None
        return record

    async def get_request(self, approval_id: UUID) -> ApprovalRequest | None:
        row = await self._session.get(ApprovalRow, str(approval_id))

        return None if row is None else mapping.row_to_approval_request(row)

    async def get_record(self, approval_id: UUID) -> ApprovalRecord | None:
        row = await self._session.get(ApprovalRow, str(approval_id))

        return None if row is None else mapping.row_to_approval_record(row)

    async def status_of(self, approval_id: UUID) -> ApprovalStatus | None:
        row = await self._session.get(ApprovalRow, str(approval_id))

        return None if row is None else ApprovalStatus(row.status)

    async def workflow_of(self, approval_id: UUID) -> UUID | None:
        row = await self._session.get(ApprovalRow, str(approval_id))

        return None if row is None else UUID(row.workflow_id)

    async def pending_for(self, workflow_id: UUID) -> ApprovalRequest | None:
        statement = (
            select(ApprovalRow)
            .where(
                ApprovalRow.workflow_id == str(workflow_id),
                ApprovalRow.status == ApprovalStatus.PENDING.value,
            )
            .order_by(ApprovalRow.requested_at)
            .limit(1)
        )
        row = (await self._session.execute(statement)).scalars().first()

        return None if row is None else mapping.row_to_approval_request(row)

    async def approved_record(
        self,
        workflow_id: UUID,
        approval_type: ApprovalType,
    ) -> ApprovalRecord | None:
        """Return the approval that authorizes an operation, if one exists."""
        statement = (
            select(ApprovalRow)
            .where(
                ApprovalRow.workflow_id == str(workflow_id),
                ApprovalRow.approval_type == approval_type.value,
                ApprovalRow.status == ApprovalStatus.APPROVED.value,
            )
            .order_by(ApprovalRow.decided_at.desc())
            .limit(1)
        )
        row = (await self._session.execute(statement)).scalars().first()

        return None if row is None else mapping.row_to_approval_record(row)

    async def list_for(self, workflow_id: UUID) -> tuple[ApprovalRequest, ...]:
        statement = (
            select(ApprovalRow)
            .where(ApprovalRow.workflow_id == str(workflow_id))
            .order_by(ApprovalRow.requested_at)
        )
        rows = (await self._session.execute(statement)).scalars().all()

        return tuple(mapping.row_to_approval_request(row) for row in rows)

    async def list_detailed(self, workflow_id: UUID) -> tuple[ApprovalRow, ...]:
        """Rows, for the API layer that needs status and decision together."""
        statement = (
            select(ApprovalRow)
            .where(ApprovalRow.workflow_id == str(workflow_id))
            .order_by(ApprovalRow.requested_at)
        )

        return tuple((await self._session.execute(statement)).scalars().all())


class ApprovalNotFoundError(LookupError):
    def __init__(self, approval_id: UUID) -> None:
        super().__init__(f"Approval {approval_id} was not found.")
        self.approval_id = approval_id


class ApprovalAlreadyDecidedError(RuntimeError):
    def __init__(self, approval_id: UUID, decision: str) -> None:
        super().__init__(f"Approval {approval_id} was already {decision}.")
        self.approval_id = approval_id
        self.decision = decision


class ProviderSessionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record(self, provider_session: ProviderSession) -> ProviderSession:
        statement = select(ProviderSessionRow).where(
            ProviderSessionRow.workflow_id == str(provider_session.workflow_id),
            ProviderSessionRow.provider == provider_session.provider.value,
            ProviderSessionRow.agent_role == provider_session.agent_role.value,
            ProviderSessionRow.session_id == provider_session.session_id,
        )
        row = (await self._session.execute(statement)).scalars().first()

        if row is None:
            self._session.add(mapping.session_to_row(provider_session))
        else:
            row.last_used_at = provider_session.last_used_at
            row.status = provider_session.status.value

        await self._session.flush()

        return provider_session

    async def list_for(self, workflow_id: UUID) -> tuple[ProviderSession, ...]:
        statement = (
            select(ProviderSessionRow)
            .where(ProviderSessionRow.workflow_id == str(workflow_id))
            .order_by(ProviderSessionRow.created_at)
        )
        rows = (await self._session.execute(statement)).scalars().all()

        return tuple(mapping.row_to_session(row) for row in rows)

    async def latest_for(
        self,
        workflow_id: UUID,
        *,
        provider: ProviderName,
        agent_role: str,
    ) -> ProviderSession | None:
        """Find a session a retry could safely resume."""
        statement = (
            select(ProviderSessionRow)
            .where(
                ProviderSessionRow.workflow_id == str(workflow_id),
                ProviderSessionRow.provider == provider.value,
                ProviderSessionRow.agent_role == agent_role,
            )
            .order_by(ProviderSessionRow.last_used_at.desc())
            .limit(1)
        )
        row = (await self._session.execute(statement)).scalars().first()

        return None if row is None else mapping.row_to_session(row)


class UsageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record(
        self,
        usage: ProviderUsage,
        *,
        workflow_id: UUID,
        step_id: UUID | None = None,
        tier: ModelTier | None = None,
        succeeded: bool = True,
    ) -> ProviderUsage:
        self._session.add(
            mapping.usage_to_row(
                usage,
                workflow_id=workflow_id,
                step_id=step_id,
                tier=tier,
                succeeded=succeeded,
                created_at=_utc_now(),
            )
        )
        await self._session.flush()

        return usage

    async def list_for(self, workflow_id: UUID) -> tuple[ProviderUsage, ...]:
        statement = (
            select(UsageRow)
            .where(UsageRow.workflow_id == str(workflow_id))
            .order_by(UsageRow.created_at, UsageRow.id)
        )
        rows = (await self._session.execute(statement)).scalars().all()

        return tuple(mapping.row_to_usage(row) for row in rows)

    async def rows_for(self, workflow_id: UUID) -> tuple[UsageRow, ...]:
        """Rows, for callers that need the tier and success flag as well."""
        statement = (
            select(UsageRow)
            .where(UsageRow.workflow_id == str(workflow_id))
            .order_by(UsageRow.created_at, UsageRow.id)
        )

        return tuple((await self._session.execute(statement)).scalars().all())


class ExecutionProfileRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def replace(
        self,
        workflow_id: UUID,
        profiles: tuple[RunStageProfile, ...],
    ) -> tuple[RunStageProfile, ...]:
        existing = await self._session.execute(
            select(RunStageProfileRow).where(
                RunStageProfileRow.workflow_id == str(workflow_id)
            )
        )
        for row in existing.scalars().all():
            await self._session.delete(row)
        await self._session.flush()

        now = _utc_now()
        self._session.add_all(
            [
                mapping.stage_profile_to_row(workflow_id, profile, created_at=now)
                for profile in profiles
            ]
        )
        await self._session.flush()
        return profiles

    async def list_for(self, workflow_id: UUID) -> tuple[RunStageProfile, ...]:
        statement = (
            select(RunStageProfileRow)
            .where(RunStageProfileRow.workflow_id == str(workflow_id))
            .order_by(RunStageProfileRow.id)
        )
        rows = (await self._session.execute(statement)).scalars().all()
        return tuple(mapping.row_to_stage_profile(row) for row in rows)

    async def for_stage(
        self, workflow_id: UUID, stage: WorkflowStage
    ) -> RunStageProfile | None:
        statement = select(RunStageProfileRow).where(
            RunStageProfileRow.workflow_id == str(workflow_id),
            RunStageProfileRow.stage == stage.value,
        )
        row = (await self._session.execute(statement)).scalars().first()
        return None if row is None else mapping.row_to_stage_profile(row)

    async def set_effective(
        self,
        workflow_id: UUID,
        stage: WorkflowStage,
        *,
        provider: ProviderName,
        model: str,
        effort: ReasoningEffort,
    ) -> RunStageProfile:
        statement = select(RunStageProfileRow).where(
            RunStageProfileRow.workflow_id == str(workflow_id),
            RunStageProfileRow.stage == stage.value,
        )
        row = (await self._session.execute(statement)).scalars().one()
        row.effective_provider = provider.value
        row.effective_model = model
        row.effective_effort = effort.value
        await self._session.flush()
        return mapping.row_to_stage_profile(row)
