"""The deterministic transition function of a run.

This module is pure: given a run aggregate and the gates already decided, it
says what must happen next. No model is consulted, nothing is executed and
nothing is written, which is what makes a run reproducible and resumable — the
same state always yields the same next action, whether it is computed a
millisecond or a week after the previous step.
"""

from dataclasses import dataclass
from enum import StrEnum, unique

from code_conductor.domain.enums import (
    AgentRole,
    ApprovalType,
    ReviewVerdict,
    WorkflowStage,
    WorkflowStatus,
)
from code_conductor.domain.state import WorkflowState

# The gate that must be approved before a stage may start.
GATE_BEFORE_STAGE: dict[WorkflowStage, ApprovalType] = {
    WorkflowStage.INVESTIGATION: ApprovalType.SPECIFICATION,
    WorkflowStage.IMPLEMENTATION: ApprovalType.IMPLEMENTATION_PLAN,
}

AGENT_FOR_STAGE: dict[WorkflowStage, AgentRole] = {
    WorkflowStage.PRODUCT_OWNER: AgentRole.PRODUCT_OWNER,
    WorkflowStage.INVESTIGATION: AgentRole.INVESTIGATOR,
    WorkflowStage.IMPLEMENTATION: AgentRole.IMPLEMENTER,
    WorkflowStage.REVIEW: AgentRole.REVIEWER,
    WorkflowStage.FINAL_SUMMARY: AgentRole.PRODUCT_OWNER,
}

TERMINAL_STATUSES = frozenset(
    {
        WorkflowStatus.COMPLETED,
        WorkflowStatus.FAILED,
        WorkflowStatus.CANCELLED,
    }
)


@unique
class ActionKind(StrEnum):
    RUN_AGENT = "run_agent"
    REQUEST_APPROVAL = "request_approval"
    RETRY_IMPLEMENTATION = "retry_implementation"
    COMMIT = "commit"
    ESCALATE = "escalate"
    WAIT_FOR_APPROVAL = "wait_for_approval"
    COMPLETE = "complete"
    STOP = "stop"


@dataclass(frozen=True, slots=True)
class NextAction:
    """What the orchestrator must do next, and why."""

    kind: ActionKind
    stage: WorkflowStage | None = None
    role: AgentRole | None = None
    approval_type: ApprovalType | None = None
    reason: str = ""


def _approved(granted: frozenset[ApprovalType], gate: ApprovalType) -> bool:
    return gate in granted


def next_action(
    state: WorkflowState,
    *,
    granted_approvals: frozenset[ApprovalType] = frozenset(),
) -> NextAction:
    """Decide the next transition for a run.

    ``granted_approvals`` lists the gates a human has already approved. A gate
    that is merely *requested* does not appear here: silence is not consent, so
    an undecided gate stops the run.
    """
    if state.status in TERMINAL_STATUSES:
        return NextAction(
            kind=ActionKind.STOP,
            reason=f"The run is {state.status.value}.",
        )

    if state.status is WorkflowStatus.ESCALATION_REQUIRED:
        return NextAction(
            kind=ActionKind.ESCALATE,
            reason=state.escalation_reason or "The run needs a human decision.",
        )

    # An open gate stops everything until somebody decides it.
    if state.pending_approval is not None:
        return NextAction(
            kind=ActionKind.WAIT_FOR_APPROVAL,
            approval_type=state.pending_approval.approval_type,
            stage=state.pending_approval.stage,
            reason="A human decision is pending.",
        )

    if state.task_specification is None:
        return NextAction(
            kind=ActionKind.RUN_AGENT,
            stage=WorkflowStage.PRODUCT_OWNER,
            role=AgentRole.PRODUCT_OWNER,
            reason="The run needs a specification.",
        )

    if not _approved(granted_approvals, ApprovalType.SPECIFICATION):
        return NextAction(
            kind=ActionKind.REQUEST_APPROVAL,
            approval_type=ApprovalType.SPECIFICATION,
            stage=WorkflowStage.INVESTIGATION,
            reason="The specification must be approved before investigating.",
        )

    if state.investigation_report is None:
        return NextAction(
            kind=ActionKind.RUN_AGENT,
            stage=WorkflowStage.INVESTIGATION,
            role=AgentRole.INVESTIGATOR,
            reason="The run needs an investigation.",
        )

    if not _approved(granted_approvals, ApprovalType.IMPLEMENTATION_PLAN):
        return NextAction(
            kind=ActionKind.REQUEST_APPROVAL,
            approval_type=ApprovalType.IMPLEMENTATION_PLAN,
            stage=WorkflowStage.IMPLEMENTATION,
            reason="The implementation plan must be approved before editing.",
        )

    if state.implementation_report is None:
        return NextAction(
            kind=ActionKind.RUN_AGENT,
            stage=WorkflowStage.IMPLEMENTATION,
            role=AgentRole.IMPLEMENTER,
            reason=f"The run needs an implementation (attempt {state.attempt}).",
        )

    if state.review_report is None:
        return NextAction(
            kind=ActionKind.RUN_AGENT,
            stage=WorkflowStage.REVIEW,
            role=AgentRole.REVIEWER,
            reason=f"The run needs a review (attempt {state.attempt}).",
        )

    if state.review_report.verdict is ReviewVerdict.REJECTED:
        # The correction loop is bounded: an agent that cannot satisfy the
        # reviewer in `max_attempts` tries is escalated to a human rather than
        # left burning quota.
        if state.attempt >= state.max_attempts:
            return NextAction(
                kind=ActionKind.ESCALATE,
                stage=WorkflowStage.REVIEW,
                reason=(
                    f"The review was rejected on attempt {state.attempt} of "
                    f"{state.max_attempts}."
                ),
            )

        return NextAction(
            kind=ActionKind.RETRY_IMPLEMENTATION,
            stage=WorkflowStage.IMPLEMENTATION,
            role=AgentRole.IMPLEMENTER,
            reason=f"The review rejected attempt {state.attempt}.",
        )

    if not _approved(granted_approvals, ApprovalType.RELEASE):
        return NextAction(
            kind=ActionKind.REQUEST_APPROVAL,
            approval_type=ApprovalType.RELEASE,
            stage=WorkflowStage.REVIEW,
            reason="The reviewed implementation must be approved by a human.",
        )

    if not _approved(granted_approvals, ApprovalType.COMMIT):
        return NextAction(
            kind=ActionKind.REQUEST_APPROVAL,
            approval_type=ApprovalType.COMMIT,
            stage=WorkflowStage.REVIEW,
            reason="Committing needs its own authorization.",
        )

    if state.final_summary is None:
        return NextAction(
            kind=ActionKind.COMMIT,
            stage=WorkflowStage.REVIEW,
            reason="The commit is authorized and can be created.",
        )

    return NextAction(
        kind=ActionKind.COMPLETE,
        stage=WorkflowStage.FINAL_SUMMARY,
        reason="Every stage finished and every gate was approved.",
    )


def summary_action() -> NextAction:
    """The step that writes the final summary, after the commit exists."""
    return NextAction(
        kind=ActionKind.RUN_AGENT,
        stage=WorkflowStage.FINAL_SUMMARY,
        role=AgentRole.PRODUCT_OWNER,
        reason="The run needs a final summary.",
    )
