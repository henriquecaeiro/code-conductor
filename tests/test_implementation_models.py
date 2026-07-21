import pytest
from pydantic import ValidationError

from code_conductor.domain.enums import (
    FileChangeType,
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


def create_file_change(
    path: str = "src/repositories/invoice_repository.py",
) -> FileChange:
    return FileChange(
        path=path,
        change_type=FileChangeType.MODIFIED,
        description="Consolidate invoice rows by municipality.",
    )


def create_command(
    command_id: str = "CMD-001",
) -> CommandExecution:
    return CommandExecution(
        command_id=command_id,
        command="python -m pytest tests/integration/test_invoices.py",
        exit_code=0,
        duration_ms=850,
        stdout_artifact_id="artifact-stdout-001",
    )


def create_test(
    test_id: str = "TST-001",
    *,
    command_id: str = "CMD-001",
    status: ExecutionTestStatus = ExecutionTestStatus.PASSED,
    passed: int = 3,
    failed: int = 0,
    skipped: int = 0,
) -> DomainTestExecution:
    return DomainTestExecution(
        test_id=test_id,
        name="Invoice endpoint integration tests",
        command_id=command_id,
        status=status,
        passed=passed,
        failed=failed,
        skipped=skipped,
        output_artifact_id="artifact-test-001",
    )


def create_implementation_report(
    *,
    changed_files: tuple[FileChange, ...] | None = None,
    commands: tuple[CommandExecution, ...] | None = None,
    tests: tuple[DomainTestExecution, ...] | None = None,
) -> ImplementationReport:
    return ImplementationReport(
        summary=("The invoice query now consolidates rows by municipality."),
        attempt=1,
        changed_files=(
            changed_files if changed_files is not None else (create_file_change(),)
        ),
        commands=(commands if commands is not None else (create_command(),)),
        tests=(tests if tests is not None else (create_test(),)),
        diff_artifact_id="artifact-diff-001",
        notes=("No database schema changes were required.",),
    )


def test_implementation_report_contains_execution_evidence() -> None:
    report = create_implementation_report()

    assert report.attempt == 1
    assert report.changed_files[0].change_type is FileChangeType.MODIFIED
    assert report.tests[0].status is ExecutionTestStatus.PASSED

    payload = report.model_dump(mode="json")

    assert payload["changed_files"][0]["change_type"] == "modified"
    assert payload["tests"][0]["status"] == "passed"


def test_passed_test_execution_requires_passed_tests() -> None:
    with pytest.raises(
        ValidationError,
        match="at least one passed test",
    ):
        create_test(
            status=ExecutionTestStatus.PASSED,
            passed=0,
        )


def test_passed_test_execution_rejects_failed_count() -> None:
    with pytest.raises(
        ValidationError,
        match="cannot contain failed tests",
    ):
        create_test(
            status=ExecutionTestStatus.PASSED,
            passed=2,
            failed=1,
        )


def test_failed_test_execution_requires_failed_tests() -> None:
    with pytest.raises(
        ValidationError,
        match="at least one failed test",
    ):
        create_test(
            status=ExecutionTestStatus.FAILED,
            passed=0,
            failed=0,
        )


def test_skipped_test_execution_requires_skipped_tests() -> None:
    with pytest.raises(
        ValidationError,
        match="at least one skipped test",
    ):
        create_test(
            status=ExecutionTestStatus.SKIPPED,
            passed=0,
            skipped=0,
        )


def test_implementation_report_rejects_duplicate_file_paths() -> None:
    with pytest.raises(
        ValidationError,
        match="Duplicate changed file paths",
    ):
        create_implementation_report(
            changed_files=(
                create_file_change(),
                create_file_change(),
            ),
        )


def test_implementation_report_rejects_duplicate_command_ids() -> None:
    with pytest.raises(
        ValidationError,
        match="Duplicate command IDs",
    ):
        create_implementation_report(
            commands=(
                create_command("CMD-001"),
                create_command("CMD-001"),
            ),
        )


def test_implementation_report_rejects_duplicate_test_ids() -> None:
    with pytest.raises(
        ValidationError,
        match="Duplicate test IDs",
    ):
        create_implementation_report(
            tests=(
                create_test("TST-001"),
                create_test("TST-001"),
            ),
        )


def test_implementation_report_rejects_unknown_command_reference() -> None:
    with pytest.raises(
        ValidationError,
        match="references unknown command ID",
    ):
        create_implementation_report(
            tests=(
                create_test(
                    command_id="CMD-999",
                ),
            ),
        )
