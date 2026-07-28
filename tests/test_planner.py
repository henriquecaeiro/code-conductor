"""The transition function is pure, so it can be exhaustively pinned down here."""

from uuid import uuid4

import pytest

from code_conductor.application.planner import ActionKind, next_action
from code_conductor.domain.approvals import ApprovalRequest
from code_conductor.domain.enums import (
    AgentRole,
    ApprovalType,
    ReviewVerdict,
    WorkflowStage,
    WorkflowStatus,
)
from code_conductor.domain.state import WorkflowState
from factories import (
    IMPLEMENTATION_REPORT,
    INVESTIGATION_REPORT,
    REJECTED_REVIEW,
    REVIEW_REPORT,
    SPECIFICATION,
    SUMMARY,
    artifact_reference,
    implementation_report,
    review_report,
)

ALL_GATES = frozenset(ApprovalType)
BEFORE_IMPLEMENTATION = frozenset(
    {ApprovalType.SPECIFICATION, ApprovalType.IMPLEMENTATION_PLAN}
)


def state(**overrides: object) -> WorkflowState:
    return WorkflowState.model_validate(overrides)


def test_a_new_run_starts_with_the_product_owner() -> None:
    action = next_action(state())

    assert action.kind is ActionKind.RUN_AGENT
    assert action.role is AgentRole.PRODUCT_OWNER
    assert action.stage is WorkflowStage.PRODUCT_OWNER


def test_the_specification_gate_comes_before_the_investigation() -> None:
    action = next_action(state(task_specification=SPECIFICATION))

    assert action.kind is ActionKind.REQUEST_APPROVAL
    assert action.approval_type is ApprovalType.SPECIFICATION


def test_the_investigation_runs_once_the_specification_is_approved() -> None:
    action = next_action(
        state(task_specification=SPECIFICATION),
        granted_approvals=frozenset({ApprovalType.SPECIFICATION}),
    )

    assert action.kind is ActionKind.RUN_AGENT
    assert action.role is AgentRole.INVESTIGATOR


def test_the_plan_gate_comes_before_any_edit() -> None:
    action = next_action(
        state(
            task_specification=SPECIFICATION,
            investigation_report=INVESTIGATION_REPORT,
            current_stage=WorkflowStage.INVESTIGATION,
        ),
        granted_approvals=frozenset({ApprovalType.SPECIFICATION}),
    )

    assert action.kind is ActionKind.REQUEST_APPROVAL
    assert action.approval_type is ApprovalType.IMPLEMENTATION_PLAN


def test_the_implementer_runs_once_the_plan_is_approved() -> None:
    action = next_action(
        state(
            task_specification=SPECIFICATION,
            investigation_report=INVESTIGATION_REPORT,
            current_stage=WorkflowStage.INVESTIGATION,
        ),
        granted_approvals=BEFORE_IMPLEMENTATION,
    )

    assert action.kind is ActionKind.RUN_AGENT
    assert action.role is AgentRole.IMPLEMENTER


def test_the_reviewer_runs_after_the_implementation() -> None:
    action = next_action(
        state(
            task_specification=SPECIFICATION,
            investigation_report=INVESTIGATION_REPORT,
            implementation_report=IMPLEMENTATION_REPORT,
            current_stage=WorkflowStage.IMPLEMENTATION,
        ),
        granted_approvals=BEFORE_IMPLEMENTATION,
    )

    assert action.kind is ActionKind.RUN_AGENT
    assert action.role is AgentRole.REVIEWER


def test_a_rejected_review_starts_another_attempt() -> None:
    action = next_action(
        state(
            task_specification=SPECIFICATION,
            investigation_report=INVESTIGATION_REPORT,
            implementation_report=IMPLEMENTATION_REPORT,
            review_report=REJECTED_REVIEW,
            current_stage=WorkflowStage.REVIEW,
            attempt=1,
            max_attempts=3,
        ),
        granted_approvals=BEFORE_IMPLEMENTATION,
    )

    assert action.kind is ActionKind.RETRY_IMPLEMENTATION
    assert action.role is AgentRole.IMPLEMENTER


def test_the_correction_loop_is_bounded() -> None:
    action = next_action(
        state(
            task_specification=SPECIFICATION,
            investigation_report=INVESTIGATION_REPORT,
            implementation_report=implementation_report(3),
            review_report=review_report(3, rejected=True),
            current_stage=WorkflowStage.REVIEW,
            attempt=3,
            max_attempts=3,
        ),
        granted_approvals=BEFORE_IMPLEMENTATION,
    )

    assert action.kind is ActionKind.ESCALATE
    assert "3 of 3" in action.reason


def test_an_approved_review_needs_a_human_release_decision() -> None:
    action = next_action(
        state(
            task_specification=SPECIFICATION,
            investigation_report=INVESTIGATION_REPORT,
            implementation_report=IMPLEMENTATION_REPORT,
            review_report=REVIEW_REPORT,
            current_stage=WorkflowStage.REVIEW,
        ),
        granted_approvals=BEFORE_IMPLEMENTATION,
    )

    assert action.kind is ActionKind.REQUEST_APPROVAL
    assert action.approval_type is ApprovalType.RELEASE


def test_committing_needs_its_own_gate() -> None:
    action = next_action(
        state(
            task_specification=SPECIFICATION,
            investigation_report=INVESTIGATION_REPORT,
            implementation_report=IMPLEMENTATION_REPORT,
            review_report=REVIEW_REPORT,
            current_stage=WorkflowStage.REVIEW,
        ),
        granted_approvals=BEFORE_IMPLEMENTATION | {ApprovalType.RELEASE},
    )

    assert action.kind is ActionKind.REQUEST_APPROVAL
    assert action.approval_type is ApprovalType.COMMIT


def test_the_commit_runs_once_it_is_authorized() -> None:
    action = next_action(
        state(
            task_specification=SPECIFICATION,
            investigation_report=INVESTIGATION_REPORT,
            implementation_report=IMPLEMENTATION_REPORT,
            review_report=REVIEW_REPORT,
            current_stage=WorkflowStage.REVIEW,
        ),
        granted_approvals=ALL_GATES,
    )

    assert action.kind is ActionKind.COMMIT


def test_a_run_completes_after_the_summary() -> None:
    workflow_id = uuid4()
    finished = WorkflowState(
        workflow_id=workflow_id,
        task_specification=SPECIFICATION,
        investigation_report=INVESTIGATION_REPORT,
        implementation_report=IMPLEMENTATION_REPORT,
        review_report=REVIEW_REPORT,
        final_summary=SUMMARY,
        current_stage=WorkflowStage.FINAL_SUMMARY,
        artifacts=(artifact_reference(workflow_id),),
    )

    action = next_action(finished, granted_approvals=ALL_GATES)

    assert action.kind is ActionKind.COMPLETE


# ----------------------------------------------------------------------
# Gates and terminal states
# ----------------------------------------------------------------------


def test_an_open_gate_stops_everything() -> None:
    workflow = WorkflowState()
    pending = ApprovalRequest(
        workflow_id=workflow.workflow_id,
        approval_type=ApprovalType.SPECIFICATION,
        stage=WorkflowStage.INVESTIGATION,
        message="Approve the specification.",
    )
    paused = workflow.model_copy(
        update={
            "status": WorkflowStatus.WAITING_APPROVAL,
            "task_specification": SPECIFICATION,
            "current_stage": WorkflowStage.INVESTIGATION,
            "pending_approval": pending,
        }
    )

    action = next_action(paused)

    assert action.kind is ActionKind.WAIT_FOR_APPROVAL


def test_silence_is_not_approval() -> None:
    # A gate that was requested but never decided must not let the run advance,
    # no matter how much of the work already exists.
    action = next_action(
        state(
            task_specification=SPECIFICATION,
            investigation_report=INVESTIGATION_REPORT,
            implementation_report=IMPLEMENTATION_REPORT,
            review_report=REVIEW_REPORT,
            current_stage=WorkflowStage.REVIEW,
        ),
        granted_approvals=frozenset(),
    )

    assert action.kind is ActionKind.REQUEST_APPROVAL
    assert action.approval_type is ApprovalType.SPECIFICATION


@pytest.mark.parametrize(
    "status",
    [WorkflowStatus.COMPLETED, WorkflowStatus.FAILED, WorkflowStatus.CANCELLED],
)
def test_a_terminal_run_stops(status: WorkflowStatus) -> None:
    workflow = WorkflowState().model_copy(update={"status": status})

    assert next_action(workflow).kind is ActionKind.STOP


def test_an_escalated_run_asks_for_a_human() -> None:
    workflow = WorkflowState().model_copy(
        update={
            "status": WorkflowStatus.ESCALATION_REQUIRED,
            "escalation_reason": "The reviewer rejected every attempt.",
        }
    )

    action = next_action(workflow)

    assert action.kind is ActionKind.ESCALATE
    assert "rejected" in action.reason


def test_the_transition_function_is_deterministic() -> None:
    workflow = state(
        task_specification=SPECIFICATION,
        investigation_report=INVESTIGATION_REPORT,
        current_stage=WorkflowStage.INVESTIGATION,
    )

    decisions = {
        next_action(workflow, granted_approvals=BEFORE_IMPLEMENTATION).kind
        for _ in range(10)
    }

    assert decisions == {ActionKind.RUN_AGENT}


def test_a_rejected_review_is_recognised_by_verdict() -> None:
    assert REJECTED_REVIEW.verdict is ReviewVerdict.REJECTED
    assert REVIEW_REPORT.verdict is ReviewVerdict.APPROVED
