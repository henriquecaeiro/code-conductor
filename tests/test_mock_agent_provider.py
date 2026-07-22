import asyncio
from time import monotonic
from uuid import uuid4

import pytest

from code_conductor.domain.agents import AgentRequest, AgentResponse
from code_conductor.domain.enums import AgentRole, ReviewVerdict, WorkflowStage
from code_conductor.domain.review import ReviewReport
from code_conductor.providers.mock import MockAgentProvider, MockScenario
from code_conductor.providers.registry import validate_output


def create_request(
    *,
    role: AgentRole,
    stage: WorkflowStage,
    expected_output_model: str,
) -> AgentRequest:
    return AgentRequest(
        workflow_id=uuid4(),
        role=role,
        stage=stage,
        instruction="Return a structured response for this workflow stage.",
        expected_output_model=expected_output_model,
    )


def test_mock_provider_returns_validated_output_for_every_role() -> None:
    requests = (
        create_request(
            role=AgentRole.PRODUCT_OWNER,
            stage=WorkflowStage.PRODUCT_OWNER,
            expected_output_model="TaskSpecification",
        ),
        create_request(
            role=AgentRole.INVESTIGATOR,
            stage=WorkflowStage.INVESTIGATION,
            expected_output_model="InvestigationReport",
        ),
        create_request(
            role=AgentRole.IMPLEMENTER,
            stage=WorkflowStage.IMPLEMENTATION,
            expected_output_model="ImplementationReport",
        ),
        create_request(
            role=AgentRole.REVIEWER,
            stage=WorkflowStage.REVIEW,
            expected_output_model="ReviewReport",
        ),
        create_request(
            role=AgentRole.PRODUCT_OWNER,
            stage=WorkflowStage.FINAL_SUMMARY,
            expected_output_model="FinalSummary",
        ),
    )

    provider = MockAgentProvider()

    for request in requests:
        response = asyncio.run(provider.execute(request))

        assert response.success is True
        assert response.output_model == request.expected_output_model
        assert response.output is not None
        assert (
            validate_output(
                expected_model_name=request.expected_output_model,
                output_model_name=response.output_model,
                output=response.output,
            )
            is not None
        )


def test_mock_provider_can_simulate_an_approved_review() -> None:
    request = create_request(
        role=AgentRole.REVIEWER,
        stage=WorkflowStage.REVIEW,
        expected_output_model="ReviewReport",
    )

    response = asyncio.run(
        MockAgentProvider(scenario=MockScenario.REVIEW_APPROVED).execute(request)
    )

    assert response.success is True
    assert response.output is not None
    report = ReviewReport.model_validate(response.output)
    assert report.verdict is ReviewVerdict.APPROVED


def test_mock_provider_can_simulate_a_rejected_review() -> None:
    request = create_request(
        role=AgentRole.REVIEWER,
        stage=WorkflowStage.REVIEW,
        expected_output_model="ReviewReport",
    )

    response = asyncio.run(
        MockAgentProvider(scenario=MockScenario.REVIEW_REJECTED).execute(request)
    )

    assert response.success is True
    assert response.output is not None
    report = ReviewReport.model_validate(response.output)
    assert report.verdict is ReviewVerdict.REJECTED


def test_mock_provider_returns_clear_model_mismatch_failure() -> None:
    request = create_request(
        role=AgentRole.PRODUCT_OWNER,
        stage=WorkflowStage.PRODUCT_OWNER,
        expected_output_model="TaskSpecification",
    )

    response = asyncio.run(
        MockAgentProvider(scenario=MockScenario.INCORRECT_OUTPUT_MODEL).execute(request)
    )

    assert response.success is False
    assert response.error_code == "output_model_mismatch"
    assert response.error_message is not None
    assert "expected 'TaskSpecification'" in response.error_message


@pytest.mark.parametrize(
    ("scenario", "error_code"),
    (
        (MockScenario.PROVIDER_ERROR, "provider_error"),
        (MockScenario.TIMEOUT, "provider_timeout"),
        (MockScenario.INVALID_JSON, "invalid_json"),
        (MockScenario.CANCELLED, "cancelled"),
    ),
)
def test_mock_provider_can_simulate_failures(
    scenario: MockScenario,
    error_code: str,
) -> None:
    request = create_request(
        role=AgentRole.PRODUCT_OWNER,
        stage=WorkflowStage.PRODUCT_OWNER,
        expected_output_model="TaskSpecification",
    )

    response = asyncio.run(MockAgentProvider(scenario=scenario).execute(request))

    assert response.success is False
    assert response.error_code == error_code
    assert response.output is None


def test_mock_provider_supports_artificial_delay() -> None:
    request = create_request(
        role=AgentRole.PRODUCT_OWNER,
        stage=WorkflowStage.PRODUCT_OWNER,
        expected_output_model="TaskSpecification",
    )

    started_at = monotonic()
    response = asyncio.run(MockAgentProvider(delay_seconds=0.02).execute(request))

    assert response.success is True
    assert response.duration_ms == 20
    assert monotonic() - started_at >= 0.02


def test_mock_provider_can_cancel_an_active_execution() -> None:
    request = create_request(
        role=AgentRole.PRODUCT_OWNER,
        stage=WorkflowStage.PRODUCT_OWNER,
        expected_output_model="TaskSpecification",
    )
    provider = MockAgentProvider(delay_seconds=1)

    async def execute_and_cancel() -> tuple[bool, AgentResponse]:
        execution = asyncio.create_task(provider.execute(request))
        await asyncio.sleep(0)
        was_cancelled = await provider.cancel(request.request_id)
        return was_cancelled, await execution

    was_cancelled, response = asyncio.run(execute_and_cancel())

    assert was_cancelled is True
    assert response.success is False
    assert response.error_code == "cancelled"


def test_mock_provider_supports_per_request_scenarios() -> None:
    request = AgentRequest(
        workflow_id=uuid4(),
        role=AgentRole.PRODUCT_OWNER,
        stage=WorkflowStage.PRODUCT_OWNER,
        instruction="Return a structured response for this workflow stage.",
        expected_output_model="TaskSpecification",
        metadata={"mock_scenario": "provider_error"},
    )

    response = asyncio.run(MockAgentProvider().execute(request))

    assert response.success is False
    assert response.error_code == "provider_error"
