"""The run orchestrator.

The orchestrator is deterministic: `planner.next_action` decides what happens
next, this module performs it. A model is never asked what to do — only to
produce the content of a step.

Each call to `advance` performs exactly one transition and commits it. That is
what makes a run resumable: the process can die between any two transitions and
the next call picks up from storage.
"""

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

from pydantic import JsonValue

from code_conductor.application.artifacts import ArtifactStore
from code_conductor.application.events import EventBroker, EventPublisher
from code_conductor.application.planner import (
    ActionKind,
    NextAction,
    next_action,
    summary_action,
)
from code_conductor.application.runtime import (
    validate_execution_configuration,
)
from code_conductor.config.schema import CodeConductorConfig
from code_conductor.domain.agents import AgentRequest
from code_conductor.domain.approvals import ApprovalRequest
from code_conductor.domain.artifacts import ArtifactReference
from code_conductor.domain.base import DomainModel
from code_conductor.domain.enums import (
    AgentRole,
    ApprovalDecision,
    ApprovalType,
    ArtifactType,
    ErrorCode,
    EventSourceType,
    ExecutionMode,
    ModelTier,
    ProviderName,
    ReasoningEffort,
    ReviewVerdict,
    StepStatus,
    WorkflowEventType,
    WorkflowStage,
    WorkflowStatus,
)
from code_conductor.domain.events import WorkflowEvent
from code_conductor.domain.providers import ProviderHealth, ProviderUsage
from code_conductor.domain.runtime import (
    CONFIGURABLE_STAGES,
    ExecutionConfiguration,
    RunStageProfile,
)
from code_conductor.domain.state import WorkflowState
from code_conductor.domain.steps import StepRecord, utc_now
from code_conductor.git.worktree import (
    WorktreeError,
    WorktreeHandle,
    WorktreeManager,
)
from code_conductor.persistence.repositories import ApprovalNotFoundError
from code_conductor.persistence.uow import Database, UnitOfWork
from code_conductor.providers.base import AgentProvider
from code_conductor.providers.factory import create_agent_provider
from code_conductor.providers.redaction import redact_secrets
from code_conductor.providers.registry import get_output_model
from code_conductor.routing.budget import (
    BudgetExceededError,
    BudgetLedger,
    PremiumApprovalRequiredError,
)
from code_conductor.routing.models import (
    Complexity,
    ModelRoutingDecision,
    ModelRoutingRequest,
)
from code_conductor.routing.router import ModelRouter, NoAvailableProviderError

ARTIFACT_FOR_STAGE: dict[WorkflowStage, ArtifactType] = {
    WorkflowStage.PRODUCT_OWNER: ArtifactType.TASK_SPECIFICATION,
    WorkflowStage.INVESTIGATION: ArtifactType.INVESTIGATION_REPORT,
    WorkflowStage.IMPLEMENTATION: ArtifactType.IMPLEMENTATION_REPORT,
    WorkflowStage.REVIEW: ArtifactType.REVIEW_REPORT,
    WorkflowStage.FINAL_SUMMARY: ArtifactType.FINAL_SUMMARY,
}

OUTPUT_MODEL_FOR_STAGE: dict[WorkflowStage, str] = {
    WorkflowStage.PRODUCT_OWNER: "TaskSpecification",
    WorkflowStage.INVESTIGATION: "InvestigationReport",
    WorkflowStage.IMPLEMENTATION: "ImplementationReport",
    WorkflowStage.REVIEW: "ReviewReport",
    WorkflowStage.FINAL_SUMMARY: "FinalSummary",
}

STATE_FIELD_FOR_STAGE: dict[WorkflowStage, str] = {
    WorkflowStage.PRODUCT_OWNER: "task_specification",
    WorkflowStage.INVESTIGATION: "investigation_report",
    WorkflowStage.IMPLEMENTATION: "implementation_report",
    WorkflowStage.REVIEW: "review_report",
    WorkflowStage.FINAL_SUMMARY: "final_summary",
}


def _stable_error_code(value: str | None) -> ErrorCode:
    """Map a provider's error string onto the stable vocabulary.

    Providers may report codes CodeConductor does not model — the mock has its
    own, and a CLI can invent one. An unrecognised code must degrade to a stable
    value rather than crash the run that was trying to report a failure.
    """
    if value is None:
        return ErrorCode.PROVIDER_UNAVAILABLE

    try:
        return ErrorCode(value)
    except ValueError:
        return ErrorCode.PROVIDER_UNAVAILABLE


class RunCancelledError(RuntimeError):
    """Raised inside a run when the operator cancelled it."""


class OrchestrationError(RuntimeError):
    """Raised when a run cannot continue for a structural reason."""


@dataclass
class RunControl:
    """Cooperative cancellation for one run."""

    cancelled: bool = False
    reason: str = ""
    active_provider: AgentProvider | None = None
    active_request_id: UUID | None = None

    async def cancel(self, reason: str) -> None:
        self.cancelled = True
        self.reason = reason

        # Killing the process tree is what actually stops a CLI mid-flight;
        # flagging the run alone would leave it running to completion.
        if self.active_provider is not None and self.active_request_id is not None:
            await self.active_provider.cancel(self.active_request_id)


@dataclass
class OrchestratorDependencies:
    database: Database
    config: CodeConductorConfig
    broker: EventBroker = field(default_factory=EventBroker)
    artifacts: ArtifactStore = field(default_factory=ArtifactStore)
    worktree_root: Path | None = None
    provider_overrides: dict[ProviderName, AgentProvider] = field(default_factory=dict)


class RunOrchestrator:
    """Drives runs one transition at a time."""

    def __init__(self, dependencies: OrchestratorDependencies) -> None:
        self._deps = dependencies
        self._router = ModelRouter(dependencies.config)
        self._controls: dict[UUID, RunControl] = {}
        self._health: dict[ProviderName, ProviderHealth] = {}
        self._providers: dict[ProviderName, AgentProvider] = {}
        # One transition at a time per run. Without this an approval arriving
        # while a transition is in flight can interleave two writers and leave
        # the aggregate inconsistent.
        self._locks: dict[UUID, asyncio.Lock] = {}

    def _lock(self, workflow_id: UUID) -> asyncio.Lock:
        return self._locks.setdefault(workflow_id, asyncio.Lock())

    # ------------------------------------------------------------------
    # Providers and health
    # ------------------------------------------------------------------

    def provider(self, name: ProviderName) -> AgentProvider:
        override = self._deps.provider_overrides.get(name)

        if override is not None:
            return override

        if name not in self._providers:
            self._providers[name] = create_agent_provider(
                name,
                config=self._deps.config,
            )

        return self._providers[name]

    async def refresh_health(
        self, *, force: bool = False
    ) -> dict[ProviderName, ProviderHealth]:
        """Probe every enabled provider once and cache the result.

        Health probes launch real processes, so they are cached for the life of
        the orchestrator rather than run before every step.
        """
        if self._health and not force:
            return self._health

        health: dict[ProviderName, ProviderHealth] = {}

        for settings in self._deps.config.providers.providers:
            if not settings.enabled:
                continue

            try:
                health[settings.name] = await self.provider(
                    settings.name
                ).health_check()
            except Exception:  # noqa: BLE001 - a broken CLI must not stop the rest
                health[settings.name] = ProviderHealth(
                    provider=settings.name,
                    installed=False,
                    authenticated=False,
                    limitations=("The health probe failed.",),
                )

        self._health = health
        return health

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def create_run(
        self,
        *,
        user_request: str,
        repository_path: Path | None = None,
        max_attempts: int = 3,
        execution_configuration: ExecutionConfiguration | None = None,
    ) -> WorkflowState:
        """Register a new run and record the request that started it."""
        state = WorkflowState(max_attempts=max_attempts)
        execution = execution_configuration or ExecutionConfiguration()
        health = (
            await self.refresh_health(force=True)
            if execution.mode is ExecutionMode.CUSTOM
            else {}
        )
        profiles = validate_execution_configuration(
            self._deps.config, execution, health
        )

        async with self._deps.database.unit_of_work() as uow:
            await uow.repositories.workflows.create(
                state,
                user_request=user_request,
                repository_path=str(repository_path) if repository_path else None,
            )
            await uow.repositories.execution_profiles.replace(
                state.workflow_id, profiles
            )
            await self._publisher(uow).publish(
                workflow_id=state.workflow_id,
                event_type=WorkflowEventType.RUN_CREATED,
                message="Run created.",
                data={
                    "max_attempts": max_attempts,
                    "execution_mode": execution.mode.value,
                },
            )
            await self._store_artifact(
                uow,
                workflow_id=state.workflow_id,
                artifact_type=ArtifactType.USER_REQUEST,
                content=user_request,
            )

        return state

    async def execution_profiles(
        self, workflow_id: UUID
    ) -> tuple[RunStageProfile, ...]:
        async with self._deps.database.unit_of_work() as uow:
            await uow.repositories.workflows.require(workflow_id)
            return await uow.repositories.execution_profiles.list_for(workflow_id)

    async def update_execution_configuration(
        self,
        workflow_id: UUID,
        execution: ExecutionConfiguration,
    ) -> tuple[RunStageProfile, ...]:
        """Replace runtime profiles only before the first step starts."""
        health = (
            await self.refresh_health(force=True)
            if execution.mode is ExecutionMode.CUSTOM
            else {}
        )
        profiles = validate_execution_configuration(
            self._deps.config, execution, health
        )

        async with self._lock(workflow_id), self._deps.database.unit_of_work() as uow:
            state = await uow.repositories.workflows.require(workflow_id)
            steps = await uow.repositories.steps.list_for(workflow_id)
            if state.status is not WorkflowStatus.CREATED or steps:
                raise OrchestrationError(
                    "Execution configuration is immutable after a run starts."
                )
            saved = await uow.repositories.execution_profiles.replace(
                workflow_id, profiles
            )
            await self._publisher(uow).publish(
                workflow_id=workflow_id,
                event_type=WorkflowEventType.MODEL_SELECTED,
                message="Execution configuration updated before start.",
                data={"execution_mode": execution.mode.value, "source": "user"},
            )
            return saved

    async def cancel(
        self, workflow_id: UUID, *, reason: str = "Cancelled by the operator."
    ) -> WorkflowState:
        """Cancel a run cooperatively and persist the decision."""
        control = self._controls.get(workflow_id)

        if control is not None:
            await control.cancel(reason)

        async with self._deps.database.unit_of_work() as uow:
            state = await uow.repositories.workflows.require(workflow_id)

            if state.status in {WorkflowStatus.COMPLETED, WorkflowStatus.CANCELLED}:
                return state

            cancelled = state.model_copy(
                update={
                    "status": WorkflowStatus.CANCELLED,
                    "pending_approval": None,
                    "updated_at": utc_now(),
                }
            )
            await uow.repositories.workflows.save(cancelled)
            await uow.repositories.workflows.mark_cancelled(workflow_id, reason=reason)
            await self._publisher(uow).publish(
                workflow_id=workflow_id,
                event_type=WorkflowEventType.RUN_CANCELLED,
                message=reason,
            )

        return cancelled

    async def drive(
        self, workflow_id: UUID, *, max_transitions: int = 40
    ) -> WorkflowState:
        """Advance a run until it needs a human, finishes, or fails.

        `max_transitions` is a loop guard, not a business rule: a planner bug
        must not spin forever.
        """
        control = self._controls.setdefault(workflow_id, RunControl())
        state: WorkflowState | None = None

        try:
            for _ in range(max_transitions):
                if control.cancelled:
                    return await self.cancel(workflow_id, reason=control.reason)

                state, progressed = await self.advance(workflow_id)

                if not progressed:
                    return state
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001 - a hung run is the worst outcome
            # Anything unexpected must still land the run in a terminal state.
            # A run left mid-flight would wait for a transition that will never
            # come, and no client could tell it apart from slow work.
            return await self._fail_run(workflow_id, error)

        if state is None:
            state = await self.state(workflow_id)

        return state

    async def _fail_run(self, workflow_id: UUID, error: Exception) -> WorkflowState:
        """Mark a run failed after an unexpected error."""
        message = redact_secrets(f"{type(error).__name__}: {error}")

        async with self._deps.database.unit_of_work() as uow:
            state = await uow.repositories.workflows.require(workflow_id)
            failed = state.model_copy(
                update={
                    "status": WorkflowStatus.FAILED,
                    "pending_approval": None,
                    "last_error": message[:2_000],
                    "updated_at": utc_now(),
                }
            )
            await uow.repositories.workflows.save(failed)
            await uow.repositories.workflows.mark_finished(workflow_id)
            await self._publisher(uow).publish(
                workflow_id=workflow_id,
                event_type=WorkflowEventType.RUN_FAILED,
                message=message,
                stage=state.current_stage,
            )

        return failed

    async def decide_approval(
        self,
        approval_id: UUID,
        *,
        decision: ApprovalDecision,
        decided_by: str = "human",
        comment: str | None = None,
    ) -> WorkflowState:
        """Record a human decision on an open gate and reopen the run.

        Deciding and clearing the gate happen in one transaction: a decision
        that was recorded but left the run marked as waiting would stall it.
        """
        workflow_id = await self._workflow_of(approval_id)

        async with self._lock(workflow_id), self._deps.database.unit_of_work() as uow:
            record = await uow.repositories.approvals.decide(
                approval_id,
                decision=decision,
                decided_by=decided_by,
                comment=comment,
            )
            state = await uow.repositories.workflows.require(workflow_id)
            reopened = state.model_copy(
                update={
                    "status": WorkflowStatus.RUNNING,
                    "pending_approval": None,
                    "updated_at": utc_now(),
                }
            )
            await uow.repositories.workflows.save(reopened)

            approved = decision is ApprovalDecision.APPROVED
            await self._publisher(uow).publish(
                workflow_id=workflow_id,
                event_type=(
                    WorkflowEventType.APPROVAL_APPROVED
                    if approved
                    else WorkflowEventType.APPROVAL_REJECTED
                ),
                message=(
                    f"{record.approval_type.value} "
                    f"{'approved' if approved else 'rejected'} by {decided_by}."
                ),
                data={
                    "approval_id": str(approval_id),
                    "approval_type": record.approval_type.value,
                },
            )

        return reopened

    async def _workflow_of(self, approval_id: UUID) -> UUID:
        async with self._deps.database.unit_of_work() as uow:
            workflow_id = await uow.repositories.approvals.workflow_of(approval_id)

        if workflow_id is None:
            raise ApprovalNotFoundError(approval_id)

        return workflow_id

    async def resume(self, workflow_id: UUID) -> WorkflowState:
        """Continue a run that was paused, interrupted or restarted."""
        async with self._deps.database.unit_of_work() as uow:
            state = await uow.repositories.workflows.require(workflow_id)

            if state.status in {WorkflowStatus.COMPLETED, WorkflowStatus.CANCELLED}:
                raise OrchestrationError(
                    f"A {state.status.value} run cannot be resumed."
                )

            await self._publisher(uow).publish(
                workflow_id=workflow_id,
                event_type=WorkflowEventType.RUN_RESUMED,
                message="Run resumed.",
            )

        self._controls[workflow_id] = RunControl()

        return await self.drive(workflow_id)

    async def state(self, workflow_id: UUID) -> WorkflowState:
        async with self._deps.database.unit_of_work() as uow:
            return await uow.repositories.workflows.require(workflow_id)

    # ------------------------------------------------------------------
    # One transition
    # ------------------------------------------------------------------

    async def advance(self, workflow_id: UUID) -> tuple[WorkflowState, bool]:
        """Perform one transition. Returns the state and whether it progressed."""
        async with self._lock(workflow_id):
            return await self._advance_locked(workflow_id)

    async def _advance_locked(self, workflow_id: UUID) -> tuple[WorkflowState, bool]:
        async with self._deps.database.unit_of_work() as uow:
            state = await uow.repositories.workflows.require(workflow_id)
            granted = await self._granted_approvals(uow, workflow_id)
            action = next_action(state, granted_approvals=granted)

        if action.kind in {
            ActionKind.STOP,
            ActionKind.WAIT_FOR_APPROVAL,
            ActionKind.COMPLETE,
        }:
            return await self._settle(workflow_id, action), False

        if action.kind is ActionKind.REQUEST_APPROVAL:
            return await self._request_approval(workflow_id, action), False

        if action.kind is ActionKind.ESCALATE:
            return await self._escalate(workflow_id, action), False

        if action.kind is ActionKind.RETRY_IMPLEMENTATION:
            return await self._retry(workflow_id, action), True

        if action.kind is ActionKind.COMMIT:
            return await self._commit(workflow_id), True

        return await self._run_agent(workflow_id, action), True

    # ------------------------------------------------------------------

    def _publisher(self, uow: UnitOfWork) -> EventPublisher:
        """Publish into an outbox drained after the transaction commits."""
        outbox: list[WorkflowEvent] = []
        broker = self._deps.broker

        def broadcast() -> None:
            for event in outbox:
                broker.publish(event)

        uow.after_commit.append(broadcast)

        return EventPublisher(uow.repositories.events, broker, outbox=outbox)

    async def _granted_approvals(
        self,
        uow: UnitOfWork,
        workflow_id: UUID,
    ) -> frozenset[ApprovalType]:
        granted: set[ApprovalType] = set()

        for approval_type in ApprovalType:
            record = await uow.repositories.approvals.approved_record(
                workflow_id,
                approval_type,
            )
            if record is not None:
                granted.add(approval_type)

        return frozenset(granted)

    async def _store_artifact(
        self,
        uow: UnitOfWork,
        *,
        workflow_id: UUID,
        artifact_type: ArtifactType,
        content: str,
        agent_role: AgentRole | None = None,
        label: str | None = None,
    ) -> ArtifactReference:
        reference = await self._deps.artifacts.store(
            uow.repositories.artifacts,
            workflow_id=workflow_id,
            artifact_type=artifact_type,
            content=content,
            created_by=(
                EventSourceType.AGENT if agent_role else EventSourceType.SYSTEM
            ),
            agent_role=agent_role,
            label=label,
        )
        await self._publisher(uow).publish(
            workflow_id=workflow_id,
            event_type=WorkflowEventType.ARTIFACT_CREATED,
            message=f"Stored {artifact_type.value}.",
            artifact_ids=(reference.artifact_id,),
            data={"artifact_type": artifact_type.value, "bytes": reference.size_bytes},
        )

        return reference

    async def _settle(self, workflow_id: UUID, action: NextAction) -> WorkflowState:
        if action.kind is not ActionKind.COMPLETE:
            return await self.state(workflow_id)

        async with self._deps.database.unit_of_work() as uow:
            state = await uow.repositories.workflows.require(workflow_id)

            if state.status is WorkflowStatus.COMPLETED:
                return state

            completed = state.model_copy(
                update={
                    "status": WorkflowStatus.COMPLETED,
                    "current_stage": WorkflowStage.FINAL_SUMMARY,
                    "updated_at": utc_now(),
                }
            )
            await uow.repositories.workflows.save(completed)
            await uow.repositories.workflows.mark_finished(workflow_id)
            await self._publisher(uow).publish(
                workflow_id=workflow_id,
                event_type=WorkflowEventType.RUN_COMPLETED,
                message="Run completed.",
                stage=WorkflowStage.FINAL_SUMMARY,
            )

        return completed

    async def _request_approval(
        self,
        workflow_id: UUID,
        action: NextAction,
    ) -> WorkflowState:
        assert action.approval_type is not None

        async with self._deps.database.unit_of_work() as uow:
            state = await uow.repositories.workflows.require(workflow_id)
            artifacts = await uow.repositories.artifacts.list_for(workflow_id)
            request = ApprovalRequest(
                workflow_id=workflow_id,
                approval_type=action.approval_type,
                stage=action.stage or state.current_stage,
                message=action.reason,
                artifact_ids=tuple(artifact.artifact_id for artifact in artifacts[-5:]),
            )

            await uow.repositories.approvals.request(
                request,
                summary=action.reason,
                risks=self._risks_for(action.approval_type),
            )

            # The aggregate requires a gate to belong to the stage the run is
            # sitting in, so opening a gate moves the run to that stage.
            paused = state.model_copy(
                update={
                    "status": WorkflowStatus.WAITING_APPROVAL,
                    "current_stage": request.stage,
                    "pending_approval": request,
                    "updated_at": utc_now(),
                }
            )
            await uow.repositories.workflows.save(paused)

            publisher = self._publisher(uow)
            await publisher.publish(
                workflow_id=workflow_id,
                event_type=WorkflowEventType.APPROVAL_REQUIRED,
                message=action.reason,
                stage=request.stage,
                data={
                    "approval_id": str(request.approval_id),
                    "approval_type": action.approval_type.value,
                },
            )
            await publisher.publish(
                workflow_id=workflow_id,
                event_type=WorkflowEventType.RUN_PAUSED,
                message=f"Waiting for the {action.approval_type.value} decision.",
                stage=request.stage,
            )

        return paused

    def _risks_for(self, approval_type: ApprovalType) -> tuple[str, ...]:
        if approval_type is ApprovalType.COMMIT:
            return ("Creates a commit on the task branch.",)

        if approval_type is ApprovalType.PUSH:
            return ("Publishes the branch to a shared remote; not reversible.",)

        return ()

    async def _escalate(self, workflow_id: UUID, action: NextAction) -> WorkflowState:
        async with self._deps.database.unit_of_work() as uow:
            state = await uow.repositories.workflows.require(workflow_id)

            if state.status is WorkflowStatus.ESCALATION_REQUIRED:
                return state

            escalated = state.model_copy(
                update={
                    "status": WorkflowStatus.ESCALATION_REQUIRED,
                    "escalation_reason": action.reason,
                    "updated_at": utc_now(),
                }
            )
            await uow.repositories.workflows.save(escalated)
            await self._publisher(uow).publish(
                workflow_id=workflow_id,
                event_type=WorkflowEventType.RUN_ESCALATED,
                message=action.reason,
                stage=action.stage,
            )

        return escalated

    async def _retry(self, workflow_id: UUID, action: NextAction) -> WorkflowState:
        """Start another implementation attempt after a rejected review."""
        async with self._deps.database.unit_of_work() as uow:
            state = await uow.repositories.workflows.require(workflow_id)
            retried = state.model_copy(
                update={
                    "attempt": state.attempt + 1,
                    "current_stage": WorkflowStage.IMPLEMENTATION,
                    "implementation_report": None,
                    "review_report": None,
                    "updated_at": utc_now(),
                }
            )
            await uow.repositories.workflows.save(retried)
            await self._publisher(uow).publish(
                workflow_id=workflow_id,
                event_type=WorkflowEventType.REVIEW_REJECTED,
                message=(
                    f"{action.reason} Starting attempt {retried.attempt} of "
                    f"{retried.max_attempts}."
                ),
                stage=WorkflowStage.REVIEW,
                data={"attempt": retried.attempt},
            )

        return retried

    # ------------------------------------------------------------------
    # Agent execution
    # ------------------------------------------------------------------

    async def _run_agent(self, workflow_id: UUID, action: NextAction) -> WorkflowState:
        assert action.stage is not None
        assert action.role is not None

        stage = action.stage
        role = action.role
        control = self._controls.setdefault(workflow_id, RunControl())

        async with self._deps.database.unit_of_work() as uow:
            state = await uow.repositories.workflows.require(workflow_id)
            git_context = await uow.repositories.workflows.git_context(workflow_id)
            user_request = await uow.repositories.workflows.get_user_request(
                workflow_id
            )
            usage_rows = await uow.repositories.usage.rows_for(workflow_id)
            profile = await uow.repositories.execution_profiles.for_stage(
                workflow_id, stage
            )

        ledger = BudgetLedger(self._deps.config.budgets.per_run)
        for row in usage_rows:
            ledger.record_call(
                provider=ProviderName(row.provider),
                model=row.model,
                tier=ModelTier(row.tier) if row.tier else ModelTier.BALANCED,
                succeeded=bool(row.succeeded),
            )

        if profile is None:
            async with self._deps.database.unit_of_work() as uow:
                existing = await uow.repositories.execution_profiles.list_for(
                    workflow_id
                )
                if not existing:
                    await uow.repositories.execution_profiles.replace(
                        workflow_id,
                        tuple(
                            RunStageProfile(
                                stage=item,
                                mode=ExecutionMode.AUTOMATIC,
                            )
                            for item in CONFIGURABLE_STAGES
                        ),
                    )
                profile = await uow.repositories.execution_profiles.for_stage(
                    workflow_id, stage
                )
        assert profile is not None

        health = await self.refresh_health(force=profile.mode is ExecutionMode.CUSTOM)
        implementer_provider = await self._implementer_provider(workflow_id)

        try:
            if profile.mode is ExecutionMode.CUSTOM:
                decision = self._custom_decision(
                    profile,
                    health=health,
                    implementer_provider=implementer_provider,
                )
            else:
                decision = self._router.route(
                    ModelRoutingRequest(
                        agent_role=role,
                        complexity=Complexity.MEDIUM,
                        requires_edit=stage is WorkflowStage.IMPLEMENTATION,
                        implementer_provider=implementer_provider,
                        # A repeated attempt is evidence the previous model could
                        # not satisfy the reviewer, which is what escalates a tier.
                        previous_failures=(
                            (ErrorCode.REVIEW_REJECTED,) * (state.attempt - 1)
                        ),
                    ),
                    health=health,
                )
        except NoAvailableProviderError as error:
            return await self._fail_step(
                workflow_id,
                stage=stage,
                role=role,
                code=ErrorCode.PROVIDER_UNAVAILABLE,
                message=str(error),
            )

        assert decision.model is not None
        capability = self._deps.config.model_capabilities.get(
            decision.provider, decision.model
        )
        requested_effort = profile.requested_effort
        effective_effort = (
            profile.effective_effort
            if profile.mode is ExecutionMode.CUSTOM
            else (
                capability.default_effort
                if capability is not None
                else ReasoningEffort.AUTOMATIC
            )
        )

        try:
            ledger.ensure_can_call(tier=decision.tier)
        except BudgetExceededError as error:
            return await self._fail_step(
                workflow_id,
                stage=stage,
                role=role,
                code=ErrorCode.BUDGET_EXCEEDED,
                message=str(error),
            )
        except PremiumApprovalRequiredError as error:
            return await self._escalate(
                workflow_id,
                NextAction(kind=ActionKind.ESCALATE, stage=stage, reason=str(error)),
            )

        step = StepRecord(
            workflow_id=workflow_id,
            stage=stage,
            role=role,
            attempt=state.attempt,
            status=StepStatus.RUNNING,
            provider=decision.provider,
            model=decision.model,
            tier=decision.tier,
            routing_reason=decision.reason,
            execution_mode=profile.mode,
            requested_effort=requested_effort,
            effective_effort=effective_effort,
        )

        async with self._deps.database.unit_of_work() as uow:
            await uow.repositories.workflows.mark_started(workflow_id)
            await uow.repositories.execution_profiles.set_effective(
                workflow_id,
                stage,
                provider=decision.provider,
                model=decision.model,
                effort=effective_effort,
            )
            await uow.repositories.steps.add(step)
            publisher = self._publisher(uow)
            await publisher.publish(
                workflow_id=workflow_id,
                event_type=WorkflowEventType.STEP_STARTED,
                message=f"{role.value} started.",
                stage=stage,
                agent_role=role,
                data={"attempt": state.attempt, "step_id": str(step.step_id)},
            )
            await publisher.publish(
                workflow_id=workflow_id,
                event_type=WorkflowEventType.PROVIDER_SELECTED,
                message=f"Selected provider {decision.provider.value}.",
                stage=stage,
                data={
                    "provider": decision.provider.value,
                    "reason": decision.reason,
                    "mode": profile.mode.value,
                    "source": profile.mode.value,
                },
            )
            await publisher.publish(
                workflow_id=workflow_id,
                event_type=WorkflowEventType.MODEL_SELECTED,
                message=f"Selected model {decision.model} ({decision.tier.value}).",
                stage=stage,
                data={
                    "model": decision.model,
                    "tier": decision.tier.value,
                    "effort": effective_effort.value,
                    "requested_effort": requested_effort.value,
                    "mode": profile.mode.value,
                    "source": profile.mode.value,
                },
            )

        working_directory = await self._working_directory(
            workflow_id,
            stage=stage,
            git_context=git_context,
        )

        provider = self.provider(decision.provider)
        request = AgentRequest(
            workflow_id=workflow_id,
            role=role,
            stage=stage,
            instruction=self._instruction(
                state, stage=stage, user_request=user_request
            ),
            expected_output_model=OUTPUT_MODEL_FOR_STAGE[stage],
            attempt=state.attempt,
            timeout_seconds=self._timeout_for(decision.provider),
            metadata=self._metadata(
                state, stage=stage, working_directory=working_directory
            )
            | {
                "model": decision.model,
                "execution_mode": profile.mode.value,
                "requested_effort": requested_effort.value,
                "reasoning_effort": effective_effort.value,
            },
        )

        control.active_provider = provider
        control.active_request_id = request.request_id

        async with self._deps.database.unit_of_work() as uow:
            await self._publisher(uow).publish(
                workflow_id=workflow_id,
                event_type=WorkflowEventType.PROVIDER_PROCESS_STARTED,
                message=f"Running {decision.provider.value}.",
                stage=stage,
            )

        try:
            response = await provider.execute(request)
        except Exception as error:  # noqa: BLE001 - surfaced as a stable code
            return await self._fail_step(
                workflow_id,
                stage=stage,
                role=role,
                code=ErrorCode.PROVIDER_UNAVAILABLE,
                message=str(error),
                step=step,
            )
        finally:
            control.active_provider = None
            control.active_request_id = None

        if control.cancelled:
            return await self.cancel(workflow_id, reason=control.reason)

        if stage is WorkflowStage.IMPLEMENTATION:
            violation = await self._agent_created_a_commit(workflow_id)

            if violation is not None:
                return await self._fail_step(
                    workflow_id,
                    stage=stage,
                    role=role,
                    code=ErrorCode.PERMISSION_DENIED,
                    message=violation,
                    step=step,
                )

        return await self._record_agent_result(
            workflow_id,
            step=step,
            stage=stage,
            role=role,
            response=response,
            decision_tier=decision.tier,
        )

    async def _agent_created_a_commit(self, workflow_id: UUID) -> str | None:
        """Detect an agent committing on its own.

        Provider flags and prompts discourage it, but neither Codex nor Cursor
        exposes a per-command denylist, so an agent with shell access could run
        `git commit` inside its worktree. Committing belongs to CodeConductor
        after a human approval, so a branch that moved on its own is a policy
        violation and the run stops.
        """
        async with self._deps.database.unit_of_work() as uow:
            context = await uow.repositories.workflows.git_context(workflow_id)

        repository = context.get("repository_path")
        worktree = context.get("worktree_path")
        branch = context.get("task_branch")

        if not repository or not worktree or not branch:
            return None

        manager = WorktreeManager(Path(repository))
        handle = WorktreeHandle(
            repository=Path(repository),
            path=Path(worktree),
            branch=branch,
            base_branch=context.get("base_branch") or "main",
        )
        ahead = await manager.commits_ahead(handle)

        if ahead == 0:
            return None

        return (
            f"The implementer created {ahead} commit(s) on {branch}. "
            "Agents may not commit: CodeConductor commits only after a human "
            "approval."
        )

    async def _implementer_provider(self, workflow_id: UUID) -> ProviderName | None:
        """Which provider actually implemented, so the reviewer can avoid it.

        Read from the recorded step rather than recomputed: rerunning the router
        with reconstructed inputs can yield a different provider, which would
        silently let review land on the one that wrote the code.
        """
        async with self._deps.database.unit_of_work() as uow:
            steps = await uow.repositories.steps.list_for(workflow_id)

        for step in reversed(steps):
            if step.stage is WorkflowStage.IMPLEMENTATION and step.provider:
                return step.provider

        return None

    def _custom_decision(
        self,
        profile: RunStageProfile,
        *,
        health: dict[ProviderName, ProviderHealth],
        implementer_provider: ProviderName | None,
    ) -> ModelRoutingDecision:
        provider = profile.effective_provider
        model = profile.effective_model
        if provider is None or model is None:
            raise NoAvailableProviderError("The custom runtime profile is incomplete.")
        provider_health = health.get(provider)
        settings = self._deps.config.providers.get(provider)
        if (
            settings is None
            or not settings.enabled
            or provider_health is None
            or not provider_health.usable
            or model not in settings.allowed_models
            or (
                provider_health.available_models
                and model not in provider_health.available_models
            )
        ):
            raise NoAvailableProviderError(
                "custom_runtime_unavailable: The selected provider/model is "
                "no longer available."
            )
        if profile.stage is WorkflowStage.REVIEW and implementer_provider is provider:
            raise NoAvailableProviderError(
                "The Reviewer must use a different provider from the Implementer."
            )
        capability = self._deps.config.model_capabilities.get(provider, model)
        if (
            capability is None
            or profile.requested_effort not in capability.supported_efforts
        ):
            raise NoAvailableProviderError(
                "custom_runtime_unavailable: The selected reasoning effort is "
                "not supported."
            )
        return ModelRoutingDecision(
            provider=provider,
            model=model,
            tier=ModelTier.BALANCED,
            reason=(
                f"custom profile for stage {profile.stage.value}; exact selection, "
                "fallback disabled"
            ),
            fallback_chain=(),
        )

    def _timeout_for(self, provider: ProviderName) -> int:
        settings = self._deps.config.providers.get(provider)

        return settings.timeout_seconds if settings else 600

    async def _working_directory(
        self,
        workflow_id: UUID,
        *,
        stage: WorkflowStage,
        git_context: dict[str, str | None],
    ) -> Path | None:
        """Give the Implementer its worktree and everyone else the repository."""
        repository = git_context.get("repository_path")

        if repository is None:
            return None

        if stage is not WorkflowStage.IMPLEMENTATION:
            worktree = git_context.get("worktree_path")
            # Review reads the change, so it looks at the worktree when there
            # is one; earlier stages read the repository itself.
            if stage is WorkflowStage.REVIEW and worktree:
                return Path(worktree)

            return Path(repository)

        existing = git_context.get("worktree_path")
        if existing:
            return Path(existing)

        handle = await self._create_worktree(workflow_id, repository=Path(repository))

        return handle.path

    async def _create_worktree(
        self,
        workflow_id: UUID,
        *,
        repository: Path,
    ) -> WorktreeHandle:
        manager = WorktreeManager(repository)
        await manager.ensure_clean()

        root = self._deps.worktree_root or (repository.parent / ".code-conductor")
        branch = f"code-conductor/run-{str(workflow_id)[:8]}"
        handle = await manager.create(
            branch=branch,
            path=root / str(workflow_id)[:8],
        )

        async with self._deps.database.unit_of_work() as uow:
            await uow.repositories.workflows.set_git_context(
                workflow_id,
                base_branch=handle.base_branch,
                task_branch=handle.branch,
                worktree_path=str(handle.path),
            )
            await self._publisher(uow).publish(
                workflow_id=workflow_id,
                event_type=WorkflowEventType.STEP_STARTED,
                message=f"Created isolated worktree on {handle.branch}.",
                stage=WorkflowStage.IMPLEMENTATION,
                data={"branch": handle.branch, "base_branch": handle.base_branch},
            )

        return handle

    def _instruction(
        self,
        state: WorkflowState,
        *,
        stage: WorkflowStage,
        user_request: str,
    ) -> str:
        if stage is WorkflowStage.PRODUCT_OWNER:
            return (
                "Turn this request into a precise, testable specification.\n\n"
                f"Request: {user_request}"
            )

        specification = state.task_specification

        if stage is WorkflowStage.INVESTIGATION:
            assert specification is not None
            return (
                "Investigate the repository and identify the root cause with "
                "evidence, then propose an implementation plan.\n\n"
                f"Title: {specification.title}\n"
                f"Objective: {specification.objective}"
            )

        if stage is WorkflowStage.IMPLEMENTATION:
            assert specification is not None
            investigation = state.investigation_report
            assert investigation is not None
            return (
                "Implement the approved scope inside this working directory. "
                "Create or update tests and run them. Do not create a commit.\n\n"
                f"Title: {specification.title}\n"
                f"Objective: {specification.objective}\n"
                f"Root cause: {investigation.root_cause}\n"
                f"Attempt: {state.attempt}"
            )

        if stage is WorkflowStage.REVIEW:
            assert specification is not None
            implementation = state.implementation_report
            assert implementation is not None
            return (
                "Review the change against the acceptance criteria. Report "
                "findings; do not modify the code.\n\n"
                f"Title: {specification.title}\n"
                f"Implementation summary: {implementation.summary}\n"
                f"Attempt: {state.attempt}"
            )

        assert specification is not None
        return (
            "Summarize the approved and committed run for the user.\n\n"
            f"Title: {specification.title}"
        )

    def _metadata(
        self,
        state: WorkflowState,
        *,
        stage: WorkflowStage,
        working_directory: Path | None,
    ) -> dict[str, JsonValue]:
        metadata: dict[str, JsonValue] = {"stage": stage.value}

        if working_directory is not None:
            metadata["working_directory"] = str(working_directory)

        if state.task_specification is not None and stage is not (
            WorkflowStage.PRODUCT_OWNER
        ):
            metadata["task_specification_json"] = (
                state.task_specification.model_dump_json()
            )

        if state.investigation_report is not None and stage in {
            WorkflowStage.IMPLEMENTATION,
            WorkflowStage.REVIEW,
            WorkflowStage.FINAL_SUMMARY,
        }:
            metadata["investigation_report_json"] = (
                state.investigation_report.model_dump_json()
            )

        # The Reviewer sees the implementation report and the diff, never the
        # Implementer's raw conversation.
        if state.implementation_report is not None and stage in {
            WorkflowStage.REVIEW,
            WorkflowStage.FINAL_SUMMARY,
        }:
            metadata["implementation_report_json"] = (
                state.implementation_report.model_dump_json()
            )

        if state.review_report is not None and stage is WorkflowStage.FINAL_SUMMARY:
            metadata["review_report_json"] = state.review_report.model_dump_json()

        return metadata

    async def _record_agent_result(
        self,
        workflow_id: UUID,
        *,
        step: StepRecord,
        stage: WorkflowStage,
        role: AgentRole,
        response: object,
        decision_tier: ModelTier,
    ) -> WorkflowState:
        from code_conductor.domain.agents import AgentResponse

        assert isinstance(response, AgentResponse)

        async with self._deps.database.unit_of_work() as uow:
            publisher = self._publisher(uow)
            await publisher.publish(
                workflow_id=workflow_id,
                event_type=WorkflowEventType.PROVIDER_OUTPUT_RECEIVED,
                message=f"{role.value} returned after {response.duration_ms} ms.",
                stage=stage,
                data={"success": response.success},
            )

            usage_payload = response.metadata.get("usage")
            if isinstance(usage_payload, dict):
                usage = ProviderUsage.model_validate(usage_payload).model_copy(
                    update={
                        "execution_mode": step.execution_mode,
                        "requested_effort": step.requested_effort,
                        "effective_effort": step.effective_effort,
                    }
                )
                await uow.repositories.usage.record(
                    usage,
                    workflow_id=workflow_id,
                    step_id=step.step_id,
                    tier=decision_tier,
                    succeeded=response.success,
                )

            session_id = response.metadata.get("session_id")
            if (
                isinstance(session_id, str)
                and session_id
                and step.provider
                and step.model
            ):
                from code_conductor.domain.providers import ProviderSession

                await uow.repositories.sessions.record(
                    ProviderSession(
                        session_id=session_id,
                        provider=step.provider,
                        model=step.model,
                        agent_role=role,
                        workflow_id=workflow_id,
                    )
                )

        if not response.success:
            return await self._fail_step(
                workflow_id,
                stage=stage,
                role=role,
                code=_stable_error_code(response.error_code),
                message=response.error_message or "The provider failed.",
                step=step,
                session_id=session_id if isinstance(session_id, str) else None,
            )

        output_model = get_output_model(OUTPUT_MODEL_FOR_STAGE[stage])
        validated = output_model.model_validate(response.output)

        if stage is WorkflowStage.FINAL_SUMMARY:
            validated = await self._reconcile_summary_artifacts(workflow_id, validated)

        async with self._deps.database.unit_of_work() as uow:
            state = await uow.repositories.workflows.require(workflow_id)
            publisher = self._publisher(uow)

            await publisher.publish(
                workflow_id=workflow_id,
                event_type=WorkflowEventType.AGENT_RESPONSE_VALIDATED,
                message=f"{OUTPUT_MODEL_FOR_STAGE[stage]} validated.",
                stage=stage,
                agent_role=role,
            )
            artifact = await self._store_artifact(
                uow,
                workflow_id=workflow_id,
                artifact_type=ARTIFACT_FOR_STAGE[stage],
                content=validated.model_dump_json(indent=2),
                agent_role=role,
                label=ARTIFACT_FOR_STAGE[stage].value,
            )

            updated = state.model_copy(
                update={
                    STATE_FIELD_FOR_STAGE[stage]: validated,
                    "status": WorkflowStatus.RUNNING,
                    "current_stage": stage,
                    "updated_at": utc_now(),
                }
            )
            await uow.repositories.workflows.save(updated)
            await uow.repositories.steps.update(
                step.model_copy(
                    update={
                        "status": StepStatus.COMPLETED,
                        "finished_at": utc_now(),
                        "duration_ms": response.duration_ms,
                        "session_id": (
                            session_id if isinstance(session_id, str) else None
                        ),
                    }
                )
            )
            await publisher.publish(
                workflow_id=workflow_id,
                event_type=WorkflowEventType.STEP_COMPLETED,
                message=f"{role.value} completed.",
                stage=stage,
                agent_role=role,
                artifact_ids=(artifact.artifact_id,),
            )

            if stage is WorkflowStage.REVIEW:
                from code_conductor.domain.review import ReviewReport

                assert isinstance(validated, ReviewReport)
                approved = validated.verdict is ReviewVerdict.APPROVED
                await publisher.publish(
                    workflow_id=workflow_id,
                    event_type=(
                        WorkflowEventType.REVIEW_APPROVED
                        if approved
                        else WorkflowEventType.REVIEW_REJECTED
                    ),
                    message=validated.summary,
                    stage=stage,
                )

        return updated

    async def _reconcile_summary_artifacts(
        self,
        workflow_id: UUID,
        summary: DomainModel,
    ) -> DomainModel:
        """Replace the artifact ids a summary claims with the ones that exist.

        A model has no way to know the ids CodeConductor assigned, so whatever
        it cites is a guess. The artifact registry is the only authority, and
        the run aggregate refuses a summary that points at nothing.
        """
        async with self._deps.database.unit_of_work() as uow:
            stored = await uow.repositories.artifacts.list_for(workflow_id)

        if not stored:
            return summary

        return summary.model_copy(
            update={"artifact_ids": tuple(artifact.artifact_id for artifact in stored)}
        )

    async def _fail_step(
        self,
        workflow_id: UUID,
        *,
        stage: WorkflowStage,
        role: AgentRole,
        code: ErrorCode,
        message: str,
        step: StepRecord | None = None,
        session_id: str | None = None,
    ) -> WorkflowState:
        """Record a failed step and stop the run with a stable error code."""
        async with self._deps.database.unit_of_work() as uow:
            state = await uow.repositories.workflows.require(workflow_id)

            if step is not None:
                await uow.repositories.steps.update(
                    step.model_copy(
                        update={
                            "status": StepStatus.FAILED,
                            "finished_at": utc_now(),
                            "error_code": code,
                            "error_message": redact_secrets(message)[:2_000],
                            "session_id": session_id,
                        }
                    )
                )

            failed = state.model_copy(
                update={
                    "status": WorkflowStatus.FAILED,
                    "last_error": redact_secrets(f"{code.value}: {message}")[:2_000],
                    "updated_at": utc_now(),
                }
            )
            await uow.repositories.workflows.save(failed)
            await uow.repositories.workflows.mark_finished(workflow_id)
            await self._publisher(uow).publish(
                workflow_id=workflow_id,
                event_type=WorkflowEventType.RUN_FAILED,
                message=f"{role.value} failed: {message}",
                stage=stage,
                data={"error_code": code.value},
            )

        return failed

    # ------------------------------------------------------------------
    # Commit
    # ------------------------------------------------------------------

    async def _commit(self, workflow_id: UUID) -> WorkflowState:
        """Create the commit, but only with a validated approval record."""
        async with self._deps.database.unit_of_work() as uow:
            state = await uow.repositories.workflows.require(workflow_id)
            git_context = await uow.repositories.workflows.git_context(workflow_id)
            approval = await uow.repositories.approvals.approved_record(
                workflow_id,
                ApprovalType.COMMIT,
            )

        repository = git_context.get("repository_path")
        worktree = git_context.get("worktree_path")
        branch = git_context.get("task_branch")

        if not repository or not worktree or not branch:
            # Nothing was implemented in a worktree, so there is nothing to
            # commit; go straight to the summary.
            return await self._run_agent(workflow_id, summary_action())

        manager = WorktreeManager(Path(repository))
        handle = WorktreeHandle(
            repository=Path(repository),
            path=Path(worktree),
            branch=branch,
            base_branch=git_context.get("base_branch") or "main",
        )

        specification = state.task_specification
        message = (
            f"fix: {specification.title.lower()}"
            if specification
            else "fix: apply reviewed change"
        )

        # A crash between the commit and persisting its sha would otherwise
        # make a resume try again and fail on a now-clean worktree.
        already_committed = await manager.commits_ahead(handle)

        if already_committed and not await manager.has_changes(handle):
            commit_sha = await manager.head_sha(handle)
            return await self._finish_commit(
                workflow_id,
                commit_sha=commit_sha,
                branch=branch,
                resumed=True,
            )

        try:
            commit_sha = await manager.commit(
                handle,
                message=message,
                workflow_id=workflow_id,
                approval=approval,
            )
        except WorktreeError as error:
            # An approved run that produced no change is an inconsistency worth
            # surfacing, not something to paper over with an empty commit.
            return await self._fail_step(
                workflow_id,
                stage=WorkflowStage.REVIEW,
                role=AgentRole.IMPLEMENTER,
                code=ErrorCode.WORKTREE_DIRTY,
                message=str(error),
            )

        return await self._finish_commit(
            workflow_id,
            commit_sha=commit_sha,
            branch=branch,
        )

    async def _finish_commit(
        self,
        workflow_id: UUID,
        *,
        commit_sha: str,
        branch: str,
        resumed: bool = False,
    ) -> WorkflowState:
        async with self._deps.database.unit_of_work() as uow:
            await uow.repositories.workflows.set_git_context(
                workflow_id,
                commit_sha=commit_sha,
            )
            await self._publisher(uow).publish(
                workflow_id=workflow_id,
                event_type=WorkflowEventType.COMMAND_FINISHED,
                message=(
                    f"Reused existing commit {commit_sha[:12]} on {branch}."
                    if resumed
                    else f"Created commit {commit_sha[:12]} on {branch}."
                ),
                stage=WorkflowStage.REVIEW,
                data={"commit_sha": commit_sha, "branch": branch},
            )

        return await self._run_agent(workflow_id, summary_action())


async def sleep_briefly() -> None:
    """Yield control so a cancelling caller can interleave."""
    await asyncio.sleep(0)
