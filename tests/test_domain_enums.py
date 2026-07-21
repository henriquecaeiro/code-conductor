import json

from code_conductor.domain.enums import (
    ReviewVerdict,
    WorkflowStage,
    WorkflowStatus,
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
