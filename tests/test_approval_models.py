from datetime import datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from code_conductor.domain.approvals import (
    ApprovalRecord,
    ApprovalRequest,
)
from code_conductor.domain.enums import (
    ApprovalDecision,
    ApprovalType,
    WorkflowStage,
)


def test_approval_request_contains_pending_decision_context() -> None:
    workflow_id = uuid4()

    request = ApprovalRequest(
        workflow_id=workflow_id,
        approval_type=ApprovalType.SPECIFICATION,
        stage=WorkflowStage.PRODUCT_OWNER,
        message="Approve the task specification.",
        artifact_ids=("artifact-specification-001",),
    )

    assert request.workflow_id == workflow_id
    assert request.approval_type is ApprovalType.SPECIFICATION
    assert request.requested_at.utcoffset() is not None

    payload = request.model_dump(mode="json")

    assert payload["approval_type"] == "specification"
    assert payload["stage"] == "product_owner"


def test_approval_request_rejects_naive_timestamp() -> None:
    with pytest.raises(
        ValidationError,
        match="must include a timezone",
    ):
        ApprovalRequest(
            workflow_id=uuid4(),
            approval_type=ApprovalType.SPECIFICATION,
            stage=WorkflowStage.PRODUCT_OWNER,
            requested_at=datetime(2026, 7, 21, 12, 0),
            message="Approve the task specification.",
        )


def test_approval_record_preserves_request_identifier() -> None:
    request = ApprovalRequest(
        workflow_id=uuid4(),
        approval_type=ApprovalType.COMMIT,
        stage=WorkflowStage.FINAL_SUMMARY,
        message="Authorize creation of the commit.",
    )

    record = ApprovalRecord(
        approval_id=request.approval_id,
        workflow_id=request.workflow_id,
        approval_type=request.approval_type,
        decision=ApprovalDecision.APPROVED,
        comment="The reviewed implementation may be committed.",
    )

    assert record.approval_id == request.approval_id
    assert record.decision is ApprovalDecision.APPROVED
    assert record.decided_at.utcoffset() is not None


def test_approval_record_rejects_naive_timestamp() -> None:
    with pytest.raises(
        ValidationError,
        match="must include a timezone",
    ):
        ApprovalRecord(
            approval_id=uuid4(),
            workflow_id=uuid4(),
            approval_type=ApprovalType.PUSH,
            decision=ApprovalDecision.REJECTED,
            decided_at=datetime(2026, 7, 21, 12, 0),
        )
