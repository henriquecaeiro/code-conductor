from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from code_conductor.domain.approvals import ApprovalRequest
from code_conductor.domain.artifacts import ArtifactReference
from code_conductor.domain.enums import (
    AcceptanceCriterionStatus,
    AgentRole,
    ApprovalType,
    ArtifactType,
    EventSourceType,
    FileChangeType,
    HypothesisStatus,
    ReviewVerdict,
    WorkflowStage,
    WorkflowStatus,
)
from code_conductor.domain.enums import (
    TestStatus as ExecutionTestStatus,
)
from code_conductor.domain.implementation import (
    CommandExecution,
    FileChange,
    ImplementationReport,
)
from code_conductor.domain.implementation import (
    TestExecution as DomainTestExecution,
)
from code_conductor.domain.investigation import (
    ImplementationStep,
    InvestigationEvidence,
    InvestigationHypothesis,
    InvestigationReport,
)
from code_conductor.domain.review import (
    AcceptanceCriterionReview,
    ReviewReport,
)
from code_conductor.domain.specification import (
    AcceptanceCriterion,
    TaskSpecification,
)
from code_conductor.domain.state import WorkflowState
from code_conductor.domain.summary import FinalSummary


def create_task_specification() -> TaskSpecification:
    return TaskSpecification(
        title="Remove duplicate municipality records",
        objective=(
            "Ensure the endpoint returns one consolidated record for each municipality."
        ),
        context="The endpoint currently returns duplicated rows.",
        constraints=("Preserve the existing response contract.",),
        acceptance_criteria=(
            AcceptanceCriterion(
                criterion_id="AC-001",
                description="Return one record for each municipality.",
                verification=("Run the duplicate municipality integration test."),
            ),
        ),
    )


def create_investigation_report() -> InvestigationReport:
    return InvestigationReport(
        summary=("The duplicate rows originate from the invoice query."),
        root_cause=(
            "The query joins invoices without consolidating rows by municipality."
        ),
        reproduction_steps=(
            "Create a municipality with multiple invoices.",
            "Call the invoice endpoint.",
            "Observe duplicate municipality records.",
        ),
        evidence=(
            InvestigationEvidence(
                evidence_id="EV-001",
                description=("The query returns one row for every invoice."),
                source="src/repositories/invoice_repository.py:82",
            ),
        ),
        hypotheses=(
            InvestigationHypothesis(
                hypothesis_id="HYP-001",
                description=("The invoice JOIN multiplies municipality rows."),
                status=HypothesisStatus.CONFIRMED,
                rationale=("The returned row count follows the invoice count."),
                evidence_ids=("EV-001",),
            ),
        ),
        implementation_plan=(
            ImplementationStep(
                step_id="STEP-001",
                description=("Consolidate invoice rows by municipality."),
                affected_files=("src/repositories/invoice_repository.py",),
                verification=("Run the invoice endpoint integration tests."),
            ),
        ),
        recommended_tests=("Run the duplicate municipality integration test.",),
    )


def create_implementation_report(
    attempt: int = 1,
) -> ImplementationReport:
    command = CommandExecution(
        command_id="CMD-001",
        command=("python -m pytest tests/integration/test_invoices.py"),
        exit_code=0,
        duration_ms=850,
    )

    test = DomainTestExecution(
        test_id="TST-001",
        name="Invoice endpoint integration tests",
        command_id=command.command_id,
        status=ExecutionTestStatus.PASSED,
        passed=3,
    )

    return ImplementationReport(
        summary=("The invoice query now consolidates municipality rows."),
        attempt=attempt,
        changed_files=(
            FileChange(
                path="src/repositories/invoice_repository.py",
                change_type=FileChangeType.MODIFIED,
                description=("Consolidate query results by municipality."),
            ),
        ),
        commands=(command,),
        tests=(test,),
        diff_artifact_id="artifact-diff-001",
    )


def create_review_report(
    attempt: int = 1,
) -> ReviewReport:
    command = CommandExecution(
        command_id="CMD-101",
        command=("python -m pytest tests/integration/test_invoices.py"),
        exit_code=0,
        duration_ms=920,
    )

    test = DomainTestExecution(
        test_id="TST-101",
        name="Reviewer invoice integration tests",
        command_id=command.command_id,
        status=ExecutionTestStatus.PASSED,
        passed=3,
    )

    return ReviewReport(
        summary=("The implementation satisfies the acceptance criteria."),
        implementation_attempt=attempt,
        verdict=ReviewVerdict.APPROVED,
        reviewed_diff_artifact_id="artifact-diff-001",
        acceptance_criteria=(
            AcceptanceCriterionReview(
                criterion_id="AC-001",
                status=AcceptanceCriterionStatus.PASSED,
                details=("The endpoint returns one municipality record."),
            ),
        ),
        commands=(command,),
        tests=(test,),
    )


def create_pending_approval(
    workflow_id: UUID,
    stage: WorkflowStage,
) -> ApprovalRequest:
    return ApprovalRequest(
        workflow_id=workflow_id,
        approval_type=ApprovalType.SPECIFICATION,
        stage=stage,
        message="Approve the current workflow result.",
    )


def create_artifact(
    workflow_id: UUID,
    artifact_id: str = "artifact-specification-001",
) -> ArtifactReference:
    return ArtifactReference(
        artifact_id=artifact_id,
        workflow_id=workflow_id,
        artifact_type=ArtifactType.TASK_SPECIFICATION,
        created_by=EventSourceType.AGENT,
        agent_role=AgentRole.PRODUCT_OWNER,
        location="artifacts/task-specification.json",
        size_bytes=500,
    )


def create_final_summary(
    artifact_ids: tuple[str, ...] = ("artifact-specification-001",),
    attempt: int = 1,
) -> FinalSummary:
    return FinalSummary(
        summary=("The duplicate municipality records were removed successfully."),
        outcome=("The endpoint now returns one consolidated municipality record."),
        implementation_attempt=attempt,
        changed_files=("src/repositories/invoice_repository.py",),
        tests_summary=("All repository and endpoint integration tests passed."),
        artifact_ids=artifact_ids,
    )


def test_workflow_state_has_safe_initial_defaults() -> None:
    state = WorkflowState()

    assert state.status is WorkflowStatus.CREATED
    assert state.current_stage is WorkflowStage.PRODUCT_OWNER
    assert state.attempt == 1
    assert state.max_attempts == 3
    assert state.event_sequence == 0
    assert state.created_at.utcoffset() is not None

    payload = state.model_dump(mode="json")

    assert payload["status"] == "created"
    assert payload["current_stage"] == "product_owner"


def test_waiting_workflow_requires_pending_approval() -> None:
    with pytest.raises(
        ValidationError,
        match="must contain a pending approval",
    ):
        WorkflowState(
            status=WorkflowStatus.WAITING_APPROVAL,
        )


def test_running_workflow_rejects_pending_approval() -> None:
    workflow_id = uuid4()

    with pytest.raises(
        ValidationError,
        match="Only a workflow waiting for approval",
    ):
        WorkflowState(
            workflow_id=workflow_id,
            status=WorkflowStatus.RUNNING,
            pending_approval=create_pending_approval(
                workflow_id,
                WorkflowStage.PRODUCT_OWNER,
            ),
        )


def test_pending_approval_must_belong_to_workflow() -> None:
    with pytest.raises(
        ValidationError,
        match="must belong to the same workflow",
    ):
        WorkflowState(
            workflow_id=uuid4(),
            status=WorkflowStatus.WAITING_APPROVAL,
            pending_approval=create_pending_approval(
                uuid4(),
                WorkflowStage.PRODUCT_OWNER,
            ),
        )


def test_pending_approval_stage_must_match_current_stage() -> None:
    workflow_id = uuid4()

    with pytest.raises(
        ValidationError,
        match="stage must match",
    ):
        WorkflowState(
            workflow_id=workflow_id,
            status=WorkflowStatus.WAITING_APPROVAL,
            current_stage=WorkflowStage.PRODUCT_OWNER,
            pending_approval=create_pending_approval(
                workflow_id,
                WorkflowStage.INVESTIGATION,
            ),
        )


def test_workflow_state_rejects_duplicate_artifact_ids() -> None:
    workflow_id = uuid4()

    with pytest.raises(
        ValidationError,
        match="Duplicate workflow artifact IDs",
    ):
        WorkflowState(
            workflow_id=workflow_id,
            artifacts=(
                create_artifact(workflow_id),
                create_artifact(workflow_id),
            ),
        )


def test_artifacts_must_belong_to_workflow() -> None:
    with pytest.raises(
        ValidationError,
        match="Artifacts must belong to the same workflow",
    ):
        WorkflowState(
            workflow_id=uuid4(),
            artifacts=(create_artifact(uuid4()),),
        )


def test_implementation_stage_requires_specification() -> None:
    with pytest.raises(
        ValidationError,
        match="requires a task specification",
    ):
        WorkflowState(
            status=WorkflowStatus.RUNNING,
            current_stage=WorkflowStage.IMPLEMENTATION,
        )


def test_implementation_stage_requires_investigation() -> None:
    with pytest.raises(
        ValidationError,
        match="requires an investigation report",
    ):
        WorkflowState(
            status=WorkflowStatus.RUNNING,
            current_stage=WorkflowStage.IMPLEMENTATION,
            task_specification=create_task_specification(),
        )


def test_workflow_attempt_cannot_exceed_limit() -> None:
    with pytest.raises(
        ValidationError,
        match="cannot exceed max_attempts",
    ):
        WorkflowState(
            attempt=4,
            max_attempts=3,
        )


def test_escalation_requires_reason() -> None:
    with pytest.raises(
        ValidationError,
        match="must include an escalation reason",
    ):
        WorkflowState(
            status=WorkflowStatus.ESCALATION_REQUIRED,
        )


def test_non_escalated_workflow_rejects_escalation_reason() -> None:
    with pytest.raises(
        ValidationError,
        match="Only a workflow requiring escalation",
    ):
        WorkflowState(
            status=WorkflowStatus.RUNNING,
            escalation_reason=("The agent could not complete the task."),
        )


def test_failed_workflow_requires_last_error() -> None:
    with pytest.raises(
        ValidationError,
        match="must include a last error",
    ):
        WorkflowState(
            status=WorkflowStatus.FAILED,
        )


def test_completed_workflow_contains_approved_review_and_summary() -> None:
    workflow_id = uuid4()

    state = WorkflowState(
        workflow_id=workflow_id,
        status=WorkflowStatus.COMPLETED,
        current_stage=WorkflowStage.FINAL_SUMMARY,
        task_specification=create_task_specification(),
        investigation_report=create_investigation_report(),
        implementation_report=create_implementation_report(),
        review_report=create_review_report(),
        final_summary=create_final_summary(),
        artifacts=(create_artifact(workflow_id),),
        event_sequence=20,
    )

    assert state.status is WorkflowStatus.COMPLETED
    assert state.review_report is not None
    assert state.final_summary is not None
    assert state.review_report.verdict is ReviewVerdict.APPROVED

    payload = state.model_dump(mode="json")

    assert payload["review_report"]["verdict"] == "approved"
    assert payload["final_summary"]["implementation_attempt"] == 1


def test_completed_workflow_requires_final_summary() -> None:
    with pytest.raises(
        ValidationError,
        match="requires a final summary",
    ):
        WorkflowState(
            status=WorkflowStatus.COMPLETED,
            current_stage=WorkflowStage.FINAL_SUMMARY,
            task_specification=create_task_specification(),
            investigation_report=create_investigation_report(),
            implementation_report=create_implementation_report(),
            review_report=create_review_report(),
        )


def test_final_summary_requires_final_summary_stage() -> None:
    workflow_id = uuid4()

    with pytest.raises(
        ValidationError,
        match="may only exist in the final summary stage",
    ):
        WorkflowState(
            workflow_id=workflow_id,
            status=WorkflowStatus.RUNNING,
            current_stage=WorkflowStage.REVIEW,
            task_specification=create_task_specification(),
            investigation_report=create_investigation_report(),
            implementation_report=create_implementation_report(),
            review_report=create_review_report(),
            final_summary=create_final_summary(),
            artifacts=(create_artifact(workflow_id),),
        )


def test_final_summary_references_existing_workflow_artifacts() -> None:
    workflow_id = uuid4()

    with pytest.raises(
        ValidationError,
        match="references unknown workflow artifact IDs",
    ):
        WorkflowState(
            workflow_id=workflow_id,
            status=WorkflowStatus.RUNNING,
            current_stage=WorkflowStage.FINAL_SUMMARY,
            task_specification=create_task_specification(),
            investigation_report=create_investigation_report(),
            implementation_report=create_implementation_report(),
            review_report=create_review_report(),
            final_summary=create_final_summary(
                artifact_ids=("artifact-unknown-001",),
            ),
            artifacts=(create_artifact(workflow_id),),
        )


def test_final_summary_attempt_matches_workflow_attempt() -> None:
    workflow_id = uuid4()

    with pytest.raises(
        ValidationError,
        match="attempt must match",
    ):
        WorkflowState(
            workflow_id=workflow_id,
            status=WorkflowStatus.RUNNING,
            current_stage=WorkflowStage.FINAL_SUMMARY,
            attempt=2,
            task_specification=create_task_specification(),
            investigation_report=create_investigation_report(),
            implementation_report=create_implementation_report(
                attempt=2,
            ),
            review_report=create_review_report(
                attempt=2,
            ),
            final_summary=create_final_summary(
                attempt=1,
            ),
            artifacts=(create_artifact(workflow_id),),
        )


def test_updated_at_cannot_be_before_created_at() -> None:
    with pytest.raises(
        ValidationError,
        match="cannot be earlier than created_at",
    ):
        WorkflowState(
            created_at=datetime(
                2026,
                7,
                21,
                12,
                0,
                tzinfo=UTC,
            ),
            updated_at=datetime(
                2026,
                7,
                21,
                11,
                0,
                tzinfo=UTC,
            ),
        )


def test_completed_workflow_survives_json_round_trip() -> None:
    workflow_id = uuid4()

    original_state = WorkflowState(
        workflow_id=workflow_id,
        status=WorkflowStatus.COMPLETED,
        current_stage=WorkflowStage.FINAL_SUMMARY,
        task_specification=create_task_specification(),
        investigation_report=create_investigation_report(),
        implementation_report=create_implementation_report(),
        review_report=create_review_report(),
        final_summary=create_final_summary(),
        artifacts=(create_artifact(workflow_id),),
        event_sequence=20,
    )

    serialized_state = original_state.model_dump_json()

    restored_state = WorkflowState.model_validate_json(serialized_state)

    assert restored_state == original_state
    assert restored_state.workflow_id == workflow_id
    assert restored_state.final_summary is not None
    assert restored_state.review_report is not None
    assert restored_state.review_report.verdict is (ReviewVerdict.APPROVED)
