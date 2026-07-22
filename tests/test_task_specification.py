import pytest
from pydantic import ValidationError

from code_conductor.domain.specification import (
    AcceptanceCriterion,
    TaskSpecification,
)


def create_acceptance_criterion() -> AcceptanceCriterion:
    return AcceptanceCriterion(
        criterion_id="AC-001",
        description="The endpoint returns one record per municipality.",
        verification="Run the endpoint integration test.",
    )


def create_task_specification() -> TaskSpecification:
    return TaskSpecification(
        title="Remove duplicate municipality records",
        objective=("Ensure that the endpoint returns one record per municipality."),
        context=(
            "The endpoint currently duplicates municipalities with multiple "
            "related records."
        ),
        constraints=(
            "Do not change the public response format.",
            "Do not modify unrelated endpoints.",
        ),
        acceptance_criteria=(create_acceptance_criterion(),),
        out_of_scope=("Database schema changes.",),
    )


def test_acceptance_criterion_strips_external_whitespace() -> None:
    criterion = AcceptanceCriterion(
        criterion_id="  AC-001  ",
        description="  Return one record per municipality.  ",
        verification="  Run the integration test.  ",
    )

    assert criterion.criterion_id == "AC-001"
    assert criterion.description == "Return one record per municipality."
    assert criterion.verification == "Run the integration test."


def test_acceptance_criterion_rejects_invalid_identifier() -> None:
    with pytest.raises(ValidationError):
        AcceptanceCriterion(
            criterion_id="criterion-1",
            description="Return one record.",
            verification="Run the test.",
        )


def test_domain_model_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        AcceptanceCriterion.model_validate(
            {
                "criterion_id": "AC-001",
                "description": "Return one record.",
                "verification": "Run the test.",
                "unexpected_field": "unexpected value",
            }
        )


def test_domain_model_is_immutable() -> None:
    criterion = create_acceptance_criterion()

    with pytest.raises(ValidationError):
        criterion.description = "Changed description."


def test_task_specification_contains_structured_contract() -> None:
    specification = create_task_specification()

    assert specification.title == "Remove duplicate municipality records"
    assert len(specification.acceptance_criteria) == 1
    assert specification.acceptance_criteria[0].criterion_id == "AC-001"
    assert specification.constraints == (
        "Do not change the public response format.",
        "Do not modify unrelated endpoints.",
    )


def test_task_specification_requires_acceptance_criteria() -> None:
    with pytest.raises(ValidationError):
        TaskSpecification(
            title="Remove duplicate records",
            objective="Ensure that duplicate records are removed correctly.",
            context="The endpoint currently returns duplicate records.",
            acceptance_criteria=(),
        )


def test_task_specification_can_be_serialized_to_json_data() -> None:
    specification = create_task_specification()

    payload = specification.model_dump(mode="json")

    assert payload["title"] == "Remove duplicate municipality records"
    assert payload["acceptance_criteria"] == [
        {
            "criterion_id": "AC-001",
            "description": ("The endpoint returns one record per municipality."),
            "verification": "Run the endpoint integration test.",
        }
    ]
