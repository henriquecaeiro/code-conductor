from collections.abc import Mapping

from pydantic import ValidationError

from code_conductor.domain.base import DomainModel
from code_conductor.domain.implementation import ImplementationReport
from code_conductor.domain.investigation import InvestigationReport
from code_conductor.domain.review import ReviewReport
from code_conductor.domain.specification import TaskSpecification
from code_conductor.domain.summary import FinalSummary

OutputModel = type[DomainModel]


class UnknownOutputModelError(ValueError):
    """Raised when a request names an output model that is not registered."""


class OutputModelMismatchError(ValueError):
    """Raised when a provider returns a model different from the requested one."""


class OutputValidationError(ValueError):
    """Raised when a provider output cannot be validated by its Pydantic model."""


OUTPUT_MODELS: Mapping[str, OutputModel] = {
    "TaskSpecification": TaskSpecification,
    "InvestigationReport": InvestigationReport,
    "ImplementationReport": ImplementationReport,
    "ReviewReport": ReviewReport,
    "FinalSummary": FinalSummary,
}


def get_output_model(model_name: str) -> OutputModel:
    """Resolve a public output-model name to its Pydantic model class."""
    try:
        return OUTPUT_MODELS[model_name]
    except KeyError as error:
        raise UnknownOutputModelError(
            f"No output model is registered with name {model_name!r}."
        ) from error


def validate_output(
    *,
    expected_model_name: str,
    output_model_name: str,
    output: object,
) -> DomainModel:
    """Validate provider JSON and ensure it matches the requested model."""
    if output_model_name != expected_model_name:
        raise OutputModelMismatchError(
            "Provider output model does not match request: "
            f"expected {expected_model_name!r}, received {output_model_name!r}."
        )

    output_model = get_output_model(expected_model_name)

    try:
        return output_model.model_validate(output)
    except ValidationError as error:
        raise OutputValidationError(
            f"Provider output is invalid for {expected_model_name!r}: {error}"
        ) from error
