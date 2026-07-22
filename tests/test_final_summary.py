import pytest
from pydantic import ValidationError

from code_conductor.domain.summary import FinalSummary


def create_final_summary() -> FinalSummary:
    return FinalSummary(
        summary=("The duplicate municipality records were removed successfully."),
        outcome=(
            "The endpoint now returns one consolidated record for each municipality."
        ),
        implementation_attempt=1,
        changed_files=(
            "src/repositories/invoice_repository.py",
            "tests/integration/test_invoices.py",
        ),
        tests_summary=("All repository and endpoint integration tests passed."),
        artifact_ids=(
            "artifact-specification-001",
            "artifact-diff-001",
        ),
        notes=("No database schema migration was required.",),
    )


def test_final_summary_contains_completed_workflow_result() -> None:
    summary = create_final_summary()

    assert summary.implementation_attempt == 1
    assert summary.changed_files == (
        "src/repositories/invoice_repository.py",
        "tests/integration/test_invoices.py",
    )

    payload = summary.model_dump(mode="json")

    assert payload["implementation_attempt"] == 1
    assert payload["artifact_ids"] == [
        "artifact-specification-001",
        "artifact-diff-001",
    ]


def test_final_summary_rejects_duplicate_file_paths() -> None:
    with pytest.raises(
        ValidationError,
        match="Duplicate final summary file paths",
    ):
        FinalSummary(
            summary="The implementation was completed successfully.",
            outcome="The endpoint now returns consolidated records.",
            implementation_attempt=1,
            changed_files=(
                "src/repository.py",
                "src/repository.py",
            ),
            tests_summary="All required tests passed successfully.",
            artifact_ids=("artifact-diff-001",),
        )


def test_final_summary_rejects_duplicate_artifact_ids() -> None:
    with pytest.raises(
        ValidationError,
        match="Duplicate final summary artifact IDs",
    ):
        FinalSummary(
            summary="The implementation was completed successfully.",
            outcome="The endpoint now returns consolidated records.",
            implementation_attempt=1,
            changed_files=("src/repository.py",),
            tests_summary="All required tests passed successfully.",
            artifact_ids=(
                "artifact-diff-001",
                "artifact-diff-001",
            ),
        )
