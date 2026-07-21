from typing import Self

from pydantic import Field, model_validator

from code_conductor.domain.base import DomainModel
from code_conductor.domain.enums import HypothesisStatus


def _find_duplicates(values: tuple[str, ...]) -> tuple[str, ...]:
    seen: set[str] = set()
    duplicates: set[str] = set()

    for value in values:
        if value in seen:
            duplicates.add(value)

        seen.add(value)

    return tuple(sorted(duplicates))


class InvestigationEvidence(DomainModel):
    evidence_id: str = Field(
        pattern=r"^EV-\d{3}$",
    )
    description: str = Field(
        min_length=1,
        max_length=1_000,
    )
    source: str = Field(
        min_length=1,
        max_length=500,
    )
    command: str | None = Field(
        default=None,
        max_length=1_000,
    )


class InvestigationHypothesis(DomainModel):
    hypothesis_id: str = Field(
        pattern=r"^HYP-\d{3}$",
    )
    description: str = Field(
        min_length=1,
        max_length=1_000,
    )
    status: HypothesisStatus
    rationale: str = Field(
        min_length=1,
        max_length=2_000,
    )
    evidence_ids: tuple[str, ...] = Field(
        default_factory=tuple,
    )


class ImplementationStep(DomainModel):
    step_id: str = Field(
        pattern=r"^STEP-\d{3}$",
    )
    description: str = Field(
        min_length=1,
        max_length=1_000,
    )
    affected_files: tuple[str, ...] = Field(
        default_factory=tuple,
    )
    verification: str = Field(
        min_length=1,
        max_length=1_000,
    )


class InvestigationReport(DomainModel):
    summary: str = Field(
        min_length=10,
        max_length=2_000,
    )
    root_cause: str = Field(
        min_length=10,
        max_length=2_000,
    )
    reproduction_steps: tuple[str, ...] = Field(
        min_length=1,
    )
    evidence: tuple[InvestigationEvidence, ...] = Field(
        min_length=1,
    )
    hypotheses: tuple[InvestigationHypothesis, ...] = Field(
        min_length=1,
    )
    implementation_plan: tuple[ImplementationStep, ...] = Field(
        min_length=1,
    )
    recommended_tests: tuple[str, ...] = Field(
        min_length=1,
    )

    @model_validator(mode="after")
    def validate_report_consistency(self) -> Self:
        evidence_ids = tuple(evidence.evidence_id for evidence in self.evidence)
        hypothesis_ids = tuple(
            hypothesis.hypothesis_id for hypothesis in self.hypotheses
        )
        step_ids = tuple(step.step_id for step in self.implementation_plan)

        duplicate_evidence_ids = _find_duplicates(evidence_ids)
        if duplicate_evidence_ids:
            formatted_ids = ", ".join(duplicate_evidence_ids)
            raise ValueError(f"Duplicate evidence IDs: {formatted_ids}.")

        duplicate_hypothesis_ids = _find_duplicates(hypothesis_ids)
        if duplicate_hypothesis_ids:
            formatted_ids = ", ".join(duplicate_hypothesis_ids)
            raise ValueError(f"Duplicate hypothesis IDs: {formatted_ids}.")

        duplicate_step_ids = _find_duplicates(step_ids)
        if duplicate_step_ids:
            formatted_ids = ", ".join(duplicate_step_ids)
            raise ValueError(f"Duplicate implementation step IDs: {formatted_ids}.")

        available_evidence_ids = set(evidence_ids)

        for hypothesis in self.hypotheses:
            unknown_evidence_ids = sorted(
                set(hypothesis.evidence_ids) - available_evidence_ids
            )

            if unknown_evidence_ids:
                formatted_ids = ", ".join(unknown_evidence_ids)
                raise ValueError(
                    f"Hypothesis {hypothesis.hypothesis_id} references "
                    f"unknown evidence IDs: {formatted_ids}."
                )

        confirmed_hypotheses = tuple(
            hypothesis
            for hypothesis in self.hypotheses
            if hypothesis.status is HypothesisStatus.CONFIRMED
        )

        if not confirmed_hypotheses:
            raise ValueError(
                "The investigation must contain at least one confirmed hypothesis."
            )

        for hypothesis in confirmed_hypotheses:
            if not hypothesis.evidence_ids:
                raise ValueError(
                    f"Confirmed hypothesis {hypothesis.hypothesis_id} "
                    "must reference at least one evidence item."
                )

        return self
