from uuid import uuid4

import pytest
from pydantic import ValidationError

from code_conductor.domain.agents import AgentRequest, AgentResponse
from code_conductor.domain.enums import AgentRole, WorkflowStage


def create_agent_request() -> AgentRequest:
    return AgentRequest(
        workflow_id=uuid4(),
        role=AgentRole.PRODUCT_OWNER,
        stage=WorkflowStage.PRODUCT_OWNER,
        instruction=("Create a structured specification from the user request."),
        expected_output_model="TaskSpecification",
        input_artifact_ids=("artifact-user-request-001",),
    )


def test_agent_request_contains_provider_independent_contract() -> None:
    request = create_agent_request()

    assert request.role is AgentRole.PRODUCT_OWNER
    assert request.stage is WorkflowStage.PRODUCT_OWNER
    assert request.attempt == 1
    assert request.timeout_seconds == 300

    payload = request.model_dump(mode="json")

    assert payload["role"] == "product_owner"
    assert payload["stage"] == "product_owner"
    assert payload["expected_output_model"] == "TaskSpecification"


def test_agent_request_rejects_incompatible_role_and_stage() -> None:
    with pytest.raises(
        ValidationError,
        match="cannot execute workflow stage",
    ):
        AgentRequest(
            workflow_id=uuid4(),
            role=AgentRole.REVIEWER,
            stage=WorkflowStage.IMPLEMENTATION,
            instruction="Implement the requested repository changes.",
            expected_output_model="ImplementationReport",
        )


def test_product_owner_can_generate_final_summary() -> None:
    request = AgentRequest(
        workflow_id=uuid4(),
        role=AgentRole.PRODUCT_OWNER,
        stage=WorkflowStage.FINAL_SUMMARY,
        instruction=("Create a final summary of the completed workflow."),
        expected_output_model="FinalSummary",
    )

    assert request.stage is WorkflowStage.FINAL_SUMMARY


def test_successful_agent_response_contains_structured_output() -> None:
    request = create_agent_request()

    response = AgentResponse(
        request_id=request.request_id,
        workflow_id=request.workflow_id,
        role=request.role,
        success=True,
        output_model="TaskSpecification",
        output={
            "title": "Remove duplicate records",
            "objective": "Return one consolidated record per municipality.",
        },
        duration_ms=820,
        raw_output_artifact_id="artifact-agent-output-001",
    )

    assert response.success is True
    assert response.output is not None
    assert response.error_code is None


def test_successful_agent_response_requires_output_model() -> None:
    request = create_agent_request()

    with pytest.raises(
        ValidationError,
        match="must include an output model",
    ):
        AgentResponse(
            request_id=request.request_id,
            workflow_id=request.workflow_id,
            role=request.role,
            success=True,
            output={
                "title": "Remove duplicate records",
            },
            duration_ms=820,
        )


def test_successful_agent_response_requires_output() -> None:
    request = create_agent_request()

    with pytest.raises(
        ValidationError,
        match="must include output",
    ):
        AgentResponse(
            request_id=request.request_id,
            workflow_id=request.workflow_id,
            role=request.role,
            success=True,
            output_model="TaskSpecification",
            duration_ms=820,
        )


def test_successful_agent_response_rejects_error_details() -> None:
    request = create_agent_request()

    with pytest.raises(
        ValidationError,
        match="cannot include error details",
    ):
        AgentResponse(
            request_id=request.request_id,
            workflow_id=request.workflow_id,
            role=request.role,
            success=True,
            output_model="TaskSpecification",
            output={
                "title": "Remove duplicate records",
            },
            duration_ms=820,
            error_code="unexpected_error",
            error_message="Unexpected provider error.",
        )


def test_failed_agent_response_requires_error_details() -> None:
    request = create_agent_request()

    with pytest.raises(
        ValidationError,
        match="must include an error code and error message",
    ):
        AgentResponse(
            request_id=request.request_id,
            workflow_id=request.workflow_id,
            role=request.role,
            success=False,
            duration_ms=300_000,
        )


def test_failed_agent_response_rejects_output() -> None:
    request = create_agent_request()

    with pytest.raises(
        ValidationError,
        match="cannot include output",
    ):
        AgentResponse(
            request_id=request.request_id,
            workflow_id=request.workflow_id,
            role=request.role,
            success=False,
            output={
                "partial": "invalid output",
            },
            duration_ms=500,
            error_code="invalid_response",
            error_message="The provider returned invalid structured data.",
        )


def test_failed_agent_response_can_reference_raw_output() -> None:
    request = create_agent_request()

    response = AgentResponse(
        request_id=request.request_id,
        workflow_id=request.workflow_id,
        role=request.role,
        success=False,
        duration_ms=500,
        raw_output_artifact_id="artifact-invalid-output-001",
        error_code="invalid_response",
        error_message="The provider returned invalid structured data.",
    )

    assert response.success is False
    assert response.raw_output_artifact_id == ("artifact-invalid-output-001")
