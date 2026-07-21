from typing import Self

from pydantic import Field, model_validator

from code_conductor.domain.base import DomainModel
from code_conductor.domain.validation import find_duplicates


class FinalSummary(DomainModel):
    summary: str = Field(
        min_length=10,
        max_length=2_000,
    )
    outcome: str = Field(
        min_length=10,
        max_length=2_000,
    )
    implementation_attempt: int = Field(
        ge=1,
    )
    changed_files: tuple[str, ...] = Field(
        min_length=1,
    )
    tests_summary: str = Field(
        min_length=10,
        max_length=1_000,
    )
    artifact_ids: tuple[str, ...] = Field(
        min_length=1,
    )
    notes: tuple[str, ...] = Field(
        default_factory=tuple,
    )

    @model_validator(mode="after")
    def validate_summary_consistency(self) -> Self:
        duplicate_file_paths = find_duplicates(self.changed_files)

        if duplicate_file_paths:
            formatted_paths = ", ".join(duplicate_file_paths)
            raise ValueError(f"Duplicate final summary file paths: {formatted_paths}.")

        duplicate_artifact_ids = find_duplicates(self.artifact_ids)

        if duplicate_artifact_ids:
            formatted_ids = ", ".join(duplicate_artifact_ids)
            raise ValueError(f"Duplicate final summary artifact IDs: {formatted_ids}.")

        return self
