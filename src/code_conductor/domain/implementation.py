from typing import Self

from pydantic import Field, model_validator

from code_conductor.domain.base import DomainModel
from code_conductor.domain.enums import FileChangeType, TestStatus


def _find_duplicates(values: tuple[str, ...]) -> tuple[str, ...]:
    seen: set[str] = set()
    duplicates: set[str] = set()

    for value in values:
        if value in seen:
            duplicates.add(value)

        seen.add(value)

    return tuple(sorted(duplicates))


class FileChange(DomainModel):
    path: str = Field(
        min_length=1,
        max_length=500,
    )
    change_type: FileChangeType
    description: str = Field(
        min_length=1,
        max_length=1_000,
    )


class CommandExecution(DomainModel):
    command_id: str = Field(
        pattern=r"^CMD-\d{3}$",
    )
    command: str = Field(
        min_length=1,
        max_length=2_000,
    )
    exit_code: int = Field(
        ge=0,
    )
    duration_ms: int = Field(
        ge=0,
    )
    stdout_artifact_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )
    stderr_artifact_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )


class TestExecution(DomainModel):
    test_id: str = Field(
        pattern=r"^TST-\d{3}$",
    )
    name: str = Field(
        min_length=1,
        max_length=500,
    )
    command_id: str = Field(
        pattern=r"^CMD-\d{3}$",
    )
    status: TestStatus
    passed: int = Field(
        default=0,
        ge=0,
    )
    failed: int = Field(
        default=0,
        ge=0,
    )
    skipped: int = Field(
        default=0,
        ge=0,
    )
    output_artifact_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )

    @model_validator(mode="after")
    def validate_test_counts(self) -> Self:
        if self.status is TestStatus.PASSED:
            if self.passed == 0:
                raise ValueError(
                    "A passed test execution must contain at least one passed test."
                )

            if self.failed != 0:
                raise ValueError("A passed test execution cannot contain failed tests.")

        if self.status is TestStatus.FAILED and self.failed == 0:
            raise ValueError(
                "A failed test execution must contain at least one failed test."
            )

        if self.status is TestStatus.SKIPPED and self.skipped == 0:
            raise ValueError(
                "A skipped test execution must contain at least one skipped test."
            )

        return self


class ImplementationReport(DomainModel):
    summary: str = Field(
        min_length=10,
        max_length=2_000,
    )
    attempt: int = Field(
        ge=1,
    )
    changed_files: tuple[FileChange, ...] = Field(
        min_length=1,
    )
    commands: tuple[CommandExecution, ...] = Field(
        min_length=1,
    )
    tests: tuple[TestExecution, ...] = Field(
        min_length=1,
    )
    diff_artifact_id: str = Field(
        min_length=1,
        max_length=200,
    )
    notes: tuple[str, ...] = Field(
        default_factory=tuple,
    )

    @model_validator(mode="after")
    def validate_report_consistency(self) -> Self:
        file_paths = tuple(changed_file.path for changed_file in self.changed_files)
        command_ids = tuple(command.command_id for command in self.commands)
        test_ids = tuple(test.test_id for test in self.tests)

        duplicate_paths = _find_duplicates(file_paths)
        if duplicate_paths:
            formatted_paths = ", ".join(duplicate_paths)
            raise ValueError(f"Duplicate changed file paths: {formatted_paths}.")

        duplicate_command_ids = _find_duplicates(command_ids)
        if duplicate_command_ids:
            formatted_ids = ", ".join(duplicate_command_ids)
            raise ValueError(f"Duplicate command IDs: {formatted_ids}.")

        duplicate_test_ids = _find_duplicates(test_ids)
        if duplicate_test_ids:
            formatted_ids = ", ".join(duplicate_test_ids)
            raise ValueError(f"Duplicate test IDs: {formatted_ids}.")

        available_command_ids = set(command_ids)

        for test in self.tests:
            if test.command_id not in available_command_ids:
                raise ValueError(
                    f"Test {test.test_id} references unknown command "
                    f"ID: {test.command_id}."
                )

        return self
