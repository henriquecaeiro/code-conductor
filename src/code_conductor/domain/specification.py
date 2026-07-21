from pydantic import Field

from code_conductor.domain.base import DomainModel


class AcceptanceCriterion(DomainModel):
    criterion_id: str = Field(
        pattern=r"^AC-\d{3}$",
    )
    description: str = Field(
        min_length=1,
        max_length=500,
    )
    verification: str = Field(
        min_length=1,
        max_length=500,
    )


class TaskSpecification(DomainModel):
    title: str = Field(
        min_length=3,
        max_length=120,
    )
    objective: str = Field(
        min_length=10,
        max_length=1_000,
    )
    context: str = Field(
        min_length=1,
        max_length=2_000,
    )
    constraints: tuple[str, ...] = Field(
        default_factory=tuple,
    )
    acceptance_criteria: tuple[AcceptanceCriterion, ...] = Field(
        min_length=1,
    )
    out_of_scope: tuple[str, ...] = Field(
        default_factory=tuple,
    )
