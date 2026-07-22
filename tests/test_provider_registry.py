import pytest

from code_conductor.domain.specification import TaskSpecification
from code_conductor.providers.registry import (
    OutputModelMismatchError,
    OutputValidationError,
    UnknownOutputModelError,
    get_output_model,
    validate_output,
)


def test_registry_resolves_task_specification() -> None:
    assert get_output_model("TaskSpecification") is TaskSpecification


def test_registry_rejects_unknown_model() -> None:
    with pytest.raises(UnknownOutputModelError, match="not registered"):
        get_output_model("UnknownReport")


def test_validation_rejects_a_different_output_model() -> None:
    with pytest.raises(OutputModelMismatchError, match="expected 'TaskSpecification'"):
        validate_output(
            expected_model_name="TaskSpecification",
            output_model_name="ReviewReport",
            output={},
        )


def test_validation_rejects_invalid_model_payload() -> None:
    with pytest.raises(OutputValidationError, match="invalid for 'TaskSpecification'"):
        validate_output(
            expected_model_name="TaskSpecification",
            output_model_name="TaskSpecification",
            output={"title": "Too short"},
        )
