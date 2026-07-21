import pytest
from pydantic import ValidationError

from code_conductor.domain.enums import (
    AcceptanceCriterionStatus,
    ReviewFindingSeverity,
    ReviewVerdict,
)
from code_conductor.domain.enums import (
    TestStatus as ExecutionTestStatus,
)
from code_conductor.domain.implementation import (
    CommandExecution,
)
from code_conductor.domain.implementation import (
    TestExecution as DomainTestExecution,
)
from code_conductor.domain.review import (
    AcceptanceCriterionReview,
    ReviewFinding,
    ReviewReport,
)


def create_criterion_review(
    criterion_id: str = "AC-001",
    *,
    status: AcceptanceCriterionStatus = (AcceptanceCriterionStatus.PASSED),
) -> AcceptanceCriterionReview:
    return AcceptanceCriterionReview(
        criterion_id=criterion_id,
        status=status,
        details="The endpoint returns one record per municipality.",
        evidence_artifact_ids=("artifact-test-001",),
    )


def create_finding(
    finding_id: str = "REV-001",
    *,
    severity: ReviewFindingSeverity = (ReviewFindingSeverity.NON_BLOCKING),
) -> ReviewFinding:
    return ReviewFinding(
        finding_id=finding_id,
        severity=severity,
        description="The query could include a clarifying comment.",
        recommendation="Document why the result is consolidated.",
        affected_file="src/repositories/invoice_repository.py",
        line=82,
    )


def create_review_command(
    command_id: str = "CMD-101",
) -> CommandExecution:
    return CommandExecution(
        command_id=command_id,
        command="python -m pytest tests/integration/test_invoices.py",
        exit_code=0,
        duration_ms=920,
        stdout_artifact_id="artifact-review-stdout-001",
    )


def create_review_test(
    test_id: str = "TST-101",
    *,
    command_id: str = "CMD-101",
    status: ExecutionTestStatus = ExecutionTestStatus.PASSED,
    passed: int = 3,
    failed: int = 0,
) -> DomainTestExecution:
    return DomainTestExecution(
        test_id=test_id,
        name="Reviewer invoice integration tests",
        command_id=command_id,
        status=status,
        passed=passed,
        failed=failed,
        output_artifact_id="artifact-review-test-001",
    )


def create_review_report(
    *,
    verdict: ReviewVerdict = ReviewVerdict.APPROVED,
    criteria: tuple[AcceptanceCriterionReview, ...] | None = None,
    findings: tuple[ReviewFinding, ...] | None = None,
    commands: tuple[CommandExecution, ...] | None = None,
    tests: tuple[DomainTestExecution, ...] | None = None,
) -> ReviewReport:
    return ReviewReport(
        summary=("The implementation satisfies the reviewed acceptance criteria."),
        implementation_attempt=1,
        verdict=verdict,
        reviewed_diff_artifact_id="artifact-diff-001",
        acceptance_criteria=(
            criteria if criteria is not None else (create_criterion_review(),)
        ),
        findings=findings if findings is not None else (),
        commands=(commands if commands is not None else (create_review_command(),)),
        tests=(tests if tests is not None else (create_review_test(),)),
    )


def test_review_finding_line_requires_affected_file() -> None:
    with pytest.raises(
        ValidationError,
        match="must include an affected file",
    ):
        ReviewFinding(
            finding_id="REV-001",
            severity=ReviewFindingSeverity.BLOCKING,
            description="The error occurs in the query.",
            recommendation="Correct the query.",
            line=82,
        )


def test_approved_review_contains_verified_result() -> None:
    report = create_review_report(
        findings=(create_finding(),),
    )

    assert report.verdict is ReviewVerdict.APPROVED
    assert report.acceptance_criteria[0].status is (AcceptanceCriterionStatus.PASSED)

    payload = report.model_dump(mode="json")

    assert payload["verdict"] == "approved"
    assert payload["findings"][0]["severity"] == "non_blocking"


def test_approved_review_rejects_failed_criterion() -> None:
    with pytest.raises(
        ValidationError,
        match="cannot contain failed acceptance criteria",
    ):
        create_review_report(
            criteria=(
                create_criterion_review(
                    status=AcceptanceCriterionStatus.FAILED,
                ),
            ),
        )


def test_approved_review_rejects_blocking_finding() -> None:
    with pytest.raises(
        ValidationError,
        match="cannot contain blocking findings",
    ):
        create_review_report(
            findings=(
                create_finding(
                    severity=ReviewFindingSeverity.BLOCKING,
                ),
            ),
        )


def test_approved_review_requires_all_tests_to_pass() -> None:
    with pytest.raises(
        ValidationError,
        match="requires all review tests to pass",
    ):
        create_review_report(
            tests=(
                create_review_test(
                    status=ExecutionTestStatus.FAILED,
                    passed=2,
                    failed=1,
                ),
            ),
        )


def test_rejected_review_requires_objective_reason() -> None:
    with pytest.raises(
        ValidationError,
        match="must contain at least one failed criterion",
    ):
        create_review_report(
            verdict=ReviewVerdict.REJECTED,
        )


def test_rejected_review_accepts_failed_criterion() -> None:
    report = create_review_report(
        verdict=ReviewVerdict.REJECTED,
        criteria=(
            create_criterion_review(
                status=AcceptanceCriterionStatus.FAILED,
            ),
        ),
    )

    assert report.verdict is ReviewVerdict.REJECTED


def test_review_report_rejects_duplicate_criterion_ids() -> None:
    with pytest.raises(
        ValidationError,
        match="Duplicate acceptance criterion IDs",
    ):
        create_review_report(
            criteria=(
                create_criterion_review("AC-001"),
                create_criterion_review("AC-001"),
            ),
        )


def test_review_report_rejects_duplicate_finding_ids() -> None:
    with pytest.raises(
        ValidationError,
        match="Duplicate review finding IDs",
    ):
        create_review_report(
            findings=(
                create_finding("REV-001"),
                create_finding("REV-001"),
            ),
        )


def test_review_report_rejects_unknown_command_reference() -> None:
    with pytest.raises(
        ValidationError,
        match="references unknown command ID",
    ):
        create_review_report(
            tests=(
                create_review_test(
                    command_id="CMD-999",
                ),
            ),
        )
