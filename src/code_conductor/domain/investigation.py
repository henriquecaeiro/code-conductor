from pydantic import Field

from code_conductor.domain.base import DomainModel
from code_conductor.domain.enums import HypothesisStatus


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
