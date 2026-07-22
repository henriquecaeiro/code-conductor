import json

from code_conductor.domain.enums import (
    AcceptanceCriterionStatus,
    AgentPermission,
    AgentRole,
    ApprovalDecision,
    ApprovalType,
    ArtifactType,
    EventSourceType,
    FileChangeType,
    HypothesisStatus,
    ReviewFindingSeverity,
    ReviewVerdict,
    WorkflowEventType,
    WorkflowStage,
    WorkflowStatus,
)
from code_conductor.domain.enums import (
    TestStatus as ExecutionTestStatus,
)


def test_workflow_stage_values_are_stable() -> None:
    assert [stage.value for stage in WorkflowStage] == [
        "product_owner",
        "investigation",
        "implementation",
        "review",
        "final_summary",
    ]


def test_workflow_status_values_are_stable() -> None:
    assert [status.value for status in WorkflowStatus] == [
        "created",
        "running",
        "waiting_approval",
        "completed",
        "failed",
        "cancelled",
        "escalation_required",
    ]


def test_review_verdict_values_are_stable() -> None:
    assert [verdict.value for verdict in ReviewVerdict] == [
        "approved",
        "rejected",
    ]


def test_string_enums_can_be_serialized_as_json() -> None:
    payload = {
        "stage": WorkflowStage.REVIEW,
        "status": WorkflowStatus.RUNNING,
        "verdict": ReviewVerdict.APPROVED,
    }

    assert json.dumps(payload) == (
        '{"stage": "review", "status": "running", "verdict": "approved"}'
    )


def test_agent_role_values_are_stable() -> None:
    assert [role.value for role in AgentRole] == [
        "product_owner",
        "investigator",
        "implementer",
        "reviewer",
    ]


def test_agent_permission_values_are_stable() -> None:
    assert [permission.value for permission in AgentPermission] == [
        "web_search",
        "fetch_url",
        "read_repository",
        "search_repository",
        "read_git_history",
        "run_diagnostic_tests",
        "run_test_suite",
        "write_code",
        "create_tests",
        "create_worktree",
        "remove_worktree",
        "create_commit",
        "push_branch",
    ]


def test_approval_type_values_are_stable() -> None:
    assert [approval_type.value for approval_type in ApprovalType] == [
        "specification",
        "implementation_plan",
        "release",
        "commit",
        "push",
    ]


def test_approval_decision_values_are_stable() -> None:
    assert [decision.value for decision in ApprovalDecision] == [
        "approved",
        "rejected",
    ]


def test_workflow_event_type_values_are_stable() -> None:
    assert [event_type.value for event_type in WorkflowEventType] == [
        "workflow_started",
        "stage_started",
        "stage_completed",
        "action_started",
        "action_completed",
        "command_started",
        "command_completed",
        "test_started",
        "test_completed",
        "artifact_created",
        "approval_required",
        "approval_approved",
        "approval_rejected",
        "review_rejected",
        "review_approved",
        "escalation_required",
        "workflow_completed",
        "workflow_failed",
        "workflow_cancelled",
    ]


def test_hypothesis_status_values_are_stable() -> None:
    assert [status.value for status in HypothesisStatus] == [
        "confirmed",
        "rejected",
        "unresolved",
    ]


def test_file_change_type_values_are_stable() -> None:
    assert [change_type.value for change_type in FileChangeType] == [
        "created",
        "modified",
        "deleted",
        "renamed",
    ]


def test_test_status_values_are_stable() -> None:
    assert [status.value for status in ExecutionTestStatus] == [
        "passed",
        "failed",
        "skipped",
        "error",
    ]


def test_acceptance_criterion_status_values_are_stable() -> None:
    assert [status.value for status in AcceptanceCriterionStatus] == [
        "passed",
        "failed",
    ]


def test_review_finding_severity_values_are_stable() -> None:
    assert [severity.value for severity in ReviewFindingSeverity] == [
        "blocking",
        "non_blocking",
    ]


def test_event_source_type_values_are_stable() -> None:
    assert [source.value for source in EventSourceType] == [
        "system",
        "user",
        "agent",
        "tool",
    ]


def test_artifact_type_values_are_stable() -> None:
    assert [artifact_type.value for artifact_type in ArtifactType] == [
        "user_request",
        "task_specification",
        "investigation_report",
        "implementation_report",
        "review_report",
        "diff",
        "command_output",
        "test_output",
        "final_summary",
    ]
