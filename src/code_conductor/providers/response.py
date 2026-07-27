from code_conductor.domain.agents import AgentRequest, AgentResponse
from code_conductor.domain.base import DomainModel
from code_conductor.providers.registry import validate_output


class AgentResponseError(ValueError):
    """Raised when a provider response is incompatible with its request."""


class AgentExecutionError(RuntimeError):
    """Raised when a provider reports an unsuccessful agent execution."""


def validate_agent_response(
    request: AgentRequest,
    response: AgentResponse,
) -> DomainModel:
    """Validate a provider response against the request that produced it."""
    if response.request_id != request.request_id:
        raise AgentResponseError("Provider response request ID does not match request.")

    if response.workflow_id != request.workflow_id:
        raise AgentResponseError(
            "Provider response workflow ID does not match request."
        )

    if response.role is not request.role:
        raise AgentResponseError("Provider response role does not match request.")

    if not response.success:
        raise AgentExecutionError(
            "Provider execution failed"
            f" ({response.error_code or 'unknown_error'}): "
            f"{response.error_message or 'No error message was provided.'}"
        )

    if response.output_model is None or response.output is None:
        raise AgentResponseError(
            "Successful provider response has no structured output."
        )

    return validate_output(
        expected_model_name=request.expected_output_model,
        output_model_name=response.output_model,
        output=response.output,
    )
