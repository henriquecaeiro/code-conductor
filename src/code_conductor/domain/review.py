from typing import Self

from pydantic import Field, model_validator

from code_conductor.domain.base import DomainModel
from code_conductor.domain.enums import (
    AcceptanceCriterionStatus,
    ReviewFindingSeverity,
    ReviewVerdict,
    TestStatus,
)
from code_conductor.domain.implementation import (
    CommandExecution,
    TestExecution,
)
from code_conductor.domain.validation import find_duplicates


class AcceptanceCriterionReview(DomainModel):
    criterion_id: str = Field(
        pattern=r"^AC-\d{3}$",
    )
    status: AcceptanceCriterionStatus
    details: str = Field(
        min_length=1,
        max_length=1_000,
    )
    evidence_artifact_ids: tuple[str, ...] = Field(
        default_factory=tuple,
    )


class ReviewFinding(DomainModel):
    finding_id: str = Field(
        pattern=r"^REV-\d{3}$",
    )
    severity: ReviewFindingSeverity
    description: str = Field(
        min_length=1,
        max_length=1_000,
    )
    recommendation: str = Field(
        min_length=1,
        max_length=1_000,
    )
    affected_file: str | None = Field(
        default=None,
        min_length=1,
        max_length=500,
    )
    line: int | None = Field(
        default=None,
        ge=1,
    )

    @model_validator(mode="after")
    def validate_location(self) -> Self:
        if self.line is not None and self.affected_file is None:
            raise ValueError(
                "A review finding with a line number must include an affected file."
            )

        return self


class ReviewReport(DomainModel):
    summary: str = Field(
        min_length=10,
        max_length=2_000,
    )
    implementation_attempt: int = Field(
        ge=1,
    )
    verdict: ReviewVerdict
    reviewed_diff_artifact_id: str = Field(
        min_length=1,
        max_length=200,
    )
    acceptance_criteria: tuple[AcceptanceCriterionReview, ...] = Field(
        min_length=1,
    )
    findings: tuple[ReviewFinding, ...] = Field(
        default_factory=tuple,
    )
    commands: tuple[CommandExecution, ...] = Field(
        min_length=1,
    )
    tests: tuple[TestExecution, ...] = Field(
        min_length=1,
    )
    notes: tuple[str, ...] = Field(
        default_factory=tuple,
    )

    @model_validator(mode="after")
    def validate_report_consistency(self) -> Self:
        criterion_ids = tuple(
            criterion.criterion_id for criterion in self.acceptance_criteria
        )
        finding_ids = tuple(finding.finding_id for finding in self.findings)
        command_ids = tuple(command.command_id for command in self.commands)
        test_ids = tuple(test.test_id for test in self.tests)

        duplicate_criterion_ids = find_duplicates(criterion_ids)
        if duplicate_criterion_ids:
            formatted_ids = ", ".join(duplicate_criterion_ids)
            raise ValueError(f"Duplicate acceptance criterion IDs: {formatted_ids}.")

        duplicate_finding_ids = find_duplicates(finding_ids)
        if duplicate_finding_ids:
            formatted_ids = ", ".join(duplicate_finding_ids)
            raise ValueError(f"Duplicate review finding IDs: {formatted_ids}.")

        duplicate_command_ids = find_duplicates(command_ids)
        if duplicate_command_ids:
            formatted_ids = ", ".join(duplicate_command_ids)
            raise ValueError(f"Duplicate review command IDs: {formatted_ids}.")

        duplicate_test_ids = find_duplicates(test_ids)
        if duplicate_test_ids:
            formatted_ids = ", ".join(duplicate_test_ids)
            raise ValueError(f"Duplicate review test IDs: {formatted_ids}.")

        available_command_ids = set(command_ids)

        for test in self.tests:
            if test.command_id not in available_command_ids:
                raise ValueError(
                    f"Review test {test.test_id} references unknown "
                    f"command ID: {test.command_id}."
                )

        failed_criteria = tuple(
            criterion
            for criterion in self.acceptance_criteria
            if criterion.status is AcceptanceCriterionStatus.FAILED
        )
        blocking_findings = tuple(
            finding
            for finding in self.findings
            if finding.severity is ReviewFindingSeverity.BLOCKING
        )
        unsuccessful_tests = tuple(
            test for test in self.tests if test.status is not TestStatus.PASSED
        )

        has_rejection_reason = bool(
            failed_criteria or blocking_findings or unsuccessful_tests
        )

        if self.verdict is ReviewVerdict.APPROVED:
            if failed_criteria:
                raise ValueError(
                    "An approved review cannot contain failed acceptance criteria."
                )

            if blocking_findings:
                raise ValueError("An approved review cannot contain blocking findings.")

            if unsuccessful_tests:
                raise ValueError(
                    "An approved review requires all review tests to pass."
                )

        if self.verdict is ReviewVerdict.REJECTED and not has_rejection_reason:
            raise ValueError(
                "A rejected review must contain at least one failed "
                "criterion, blocking finding, or unsuccessful test."
            )

        return self
