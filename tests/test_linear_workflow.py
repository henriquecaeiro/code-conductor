import asyncio
import json
from typing import Any, cast
from uuid import uuid4

import pytest
from langgraph.runtime import Runtime
from pydantic import TypeAdapter

from code_conductor.domain import (
    AgentRequest,
    AgentResponse,
    FinalSummary,
    ImplementationReport,
    InvestigationReport,
    ReviewReport,
    TaskSpecification,
)
from code_conductor.domain.enums import AgentRole, WorkflowStage
from code_conductor.providers import (
    MockAgentProvider,
    MockScenario,
    create_agent_provider,
)
from code_conductor.workflows import (
    LinearWorkflowContext,
    LinearWorkflowState,
    linear_workflow,
)
from code_conductor.workflows.linear import (
    final_summary_node,
    implementer_node,
    investigator_node,
    product_owner_node,
    reviewer_node,
)


def run_linear_workflow(
    user_request: str,
    *,
    provider: MockAgentProvider | None = None,
) -> dict[str, Any]:
    active_provider = provider or create_agent_provider("mock")

    result = asyncio.run(
        linear_workflow.ainvoke(
            {
                "workflow_id": uuid4(),
                "user_request": user_request,
                "attempt": 1,
                "executed_nodes": (),
            },
            context=LinearWorkflowContext(
                provider=active_provider,
            ),
        )
    )

    return cast(dict[str, Any], result)


def test_product_owner_generates_task_specification() -> None:
    result = run_linear_workflow(
        "Remove duplicated municipality records from the invoice endpoint."
    )

    assert "task_specification" in result

    specification = result["task_specification"]

    assert isinstance(
        specification,
        TaskSpecification,
    )
    assert specification.title
    assert specification.objective
    assert specification.acceptance_criteria


def test_investigator_generates_investigation_report() -> None:
    result = run_linear_workflow(
        "Remove duplicated municipality records from the invoice endpoint."
    )

    assert "investigation_report" in result

    report = result["investigation_report"]

    assert isinstance(
        report,
        InvestigationReport,
    )
    assert report.summary
    assert report.root_cause
    assert report.reproduction_steps
    assert report.evidence
    assert report.hypotheses
    assert report.implementation_plan
    assert report.recommended_tests


def test_investigation_report_contains_confirmed_hypothesis() -> None:
    result = run_linear_workflow("Investigate duplicate municipality records.")

    report = result["investigation_report"]

    assert isinstance(
        report,
        InvestigationReport,
    )

    confirmed_hypotheses = tuple(
        hypothesis
        for hypothesis in report.hypotheses
        if hypothesis.status.value == "confirmed"
    )

    assert confirmed_hypotheses
    assert confirmed_hypotheses[0].evidence_ids


def test_linear_workflow_preserves_previous_results() -> None:
    result = run_linear_workflow("Investigate duplicate municipality records.")

    assert isinstance(
        result["task_specification"],
        TaskSpecification,
    )
    assert isinstance(
        result["investigation_report"],
        InvestigationReport,
    )
    assert isinstance(result["implementation_report"], ImplementationReport)
    assert isinstance(result["review_report"], ReviewReport)
    assert isinstance(result["final_summary"], FinalSummary)


def test_linear_workflow_generates_all_expected_outputs() -> None:
    result = run_linear_workflow("Implement the deterministic offline workflow.")

    assert isinstance(result["task_specification"], TaskSpecification)
    assert isinstance(result["investigation_report"], InvestigationReport)
    assert isinstance(result["implementation_report"], ImplementationReport)
    assert isinstance(result["review_report"], ReviewReport)
    assert isinstance(result["final_summary"], FinalSummary)

    assert result["implementation_report"].attempt == result["attempt"]
    assert result["review_report"].implementation_attempt == result["attempt"]
    assert result["final_summary"].implementation_attempt == result["attempt"]


def test_linear_workflow_preserves_the_current_attempt() -> None:
    result = asyncio.run(
        linear_workflow.ainvoke(
            {
                "workflow_id": uuid4(),
                "user_request": "Execute a workflow on its second attempt.",
                "attempt": 2,
                "executed_nodes": (),
            },
            context=LinearWorkflowContext(provider=MockAgentProvider()),
        )
    )

    assert result["implementation_report"].attempt == 2
    assert result["review_report"].implementation_attempt == 2
    assert result["final_summary"].implementation_attempt == 2


def test_linear_workflow_executes_nodes_in_order() -> None:
    result = run_linear_workflow(
        "Remove duplicated municipality records from the invoice endpoint."
    )

    assert result["executed_nodes"] == (
        "product_owner",
        "investigator",
        "implementer",
        "reviewer",
        "final_summary",
    )


def test_linear_workflow_preserves_user_request() -> None:
    user_request = "Remove duplicated municipality records from the invoice endpoint."

    result = run_linear_workflow(user_request)

    assert result["user_request"] == user_request


def test_linear_workflow_preserves_workflow_identifier() -> None:
    provider = create_agent_provider("mock")
    workflow_id = uuid4()

    result = asyncio.run(
        linear_workflow.ainvoke(
            {
                "workflow_id": workflow_id,
                "user_request": ("Create a structured task specification."),
                "attempt": 1,
                "executed_nodes": (),
            },
            context=LinearWorkflowContext(
                provider=provider,
            ),
        )
    )

    assert result["workflow_id"] == workflow_id


def test_linear_workflow_can_run_more_than_once() -> None:
    first_result = run_linear_workflow("First workflow execution.")
    second_result = run_linear_workflow("Second workflow execution.")

    assert first_result["executed_nodes"] == (
        "product_owner",
        "investigator",
        "implementer",
        "reviewer",
        "final_summary",
    )
    assert second_result["executed_nodes"] == (
        "product_owner",
        "investigator",
        "implementer",
        "reviewer",
        "final_summary",
    )

    assert first_result["user_request"] != (second_result["user_request"])
    assert first_result["workflow_id"] != (second_result["workflow_id"])
    assert first_result["task_specification"] is not second_result["task_specification"]
    assert first_result["final_summary"] is not second_result["final_summary"]


def test_linear_workflow_state_can_be_serialized() -> None:
    result = run_linear_workflow("Serialize a complete workflow state.")

    payload = TypeAdapter(LinearWorkflowState).dump_json(
        cast(LinearWorkflowState, result)
    )
    serialized_state = json.loads(payload)

    assert serialized_state["implementation_report"]["attempt"] == 1
    assert serialized_state["review_report"]["verdict"] == "approved"
    assert serialized_state["final_summary"]["implementation_attempt"] == 1


class RecordingMockAgentProvider(MockAgentProvider):
    def __init__(self) -> None:
        super().__init__()
        self.requests: list[AgentRequest] = []

    async def execute(self, request: AgentRequest) -> AgentResponse:
        self.requests.append(request)
        return await super().execute(request)


class InvalidPayloadMockAgentProvider(MockAgentProvider):
    async def execute(self, request: AgentRequest) -> AgentResponse:
        response = await super().execute(request)
        return response.model_copy(update={"output": {"title": "Invalid"}})


def test_all_agent_requests_belong_to_the_workflow() -> None:
    provider = RecordingMockAgentProvider()
    workflow_id = uuid4()

    asyncio.run(
        linear_workflow.ainvoke(
            {
                "workflow_id": workflow_id,
                "user_request": "Keep every agent request in one workflow.",
                "attempt": 1,
                "executed_nodes": (),
            },
            context=LinearWorkflowContext(provider=provider),
        )
    )

    assert len(provider.requests) == 5
    assert {request.workflow_id for request in provider.requests} == {workflow_id}
    assert {request.attempt for request in provider.requests} == {1}


def test_workflow_stops_when_product_owner_fails() -> None:
    with pytest.raises(RuntimeError, match="provider_error"):
        run_linear_workflow(
            "Fail before producing the first result.",
            provider=MockAgentProvider(scenario=MockScenario.PROVIDER_ERROR),
        )


def test_workflow_stops_when_provider_returns_an_incorrect_model() -> None:
    with pytest.raises(RuntimeError, match="output_model_mismatch"):
        run_linear_workflow(
            "Return the wrong output model.",
            provider=MockAgentProvider(scenario=MockScenario.INCORRECT_OUTPUT_MODEL),
        )


def test_workflow_stops_when_provider_returns_an_invalid_payload() -> None:
    with pytest.raises(ValueError, match="invalid for 'TaskSpecification'"):
        run_linear_workflow(
            "Return an invalid payload.",
            provider=InvalidPayloadMockAgentProvider(),
        )


def test_workflow_stops_when_reviewer_rejects_the_implementation() -> None:
    with pytest.raises(ValueError, match="requires an approved review"):
        run_linear_workflow(
            "Reject the implementation before final summary.",
            provider=MockAgentProvider(scenario=MockScenario.REVIEW_REJECTED),
        )


def runtime_for(provider: MockAgentProvider) -> Runtime[LinearWorkflowContext]:
    return Runtime(context=LinearWorkflowContext(provider=provider))


async def state_before_implementation() -> LinearWorkflowState:
    provider = MockAgentProvider()
    runtime = runtime_for(provider)
    state: LinearWorkflowState = {
        "workflow_id": uuid4(),
        "user_request": "Prepare state for node precondition testing.",
        "attempt": 1,
        "executed_nodes": (),
    }
    product_owner_update = await product_owner_node(state, runtime)
    state["task_specification"] = product_owner_update["task_specification"]
    state["executed_nodes"] = product_owner_update["executed_nodes"]

    investigation_update = await investigator_node(state, runtime)
    state["investigation_report"] = investigation_update["investigation_report"]
    state["executed_nodes"] = investigation_update["executed_nodes"]
    return state


async def state_before_review() -> LinearWorkflowState:
    provider = MockAgentProvider()
    runtime = runtime_for(provider)
    state = await state_before_implementation()
    implementation_update = await implementer_node(state, runtime)
    state["implementation_report"] = implementation_update["implementation_report"]
    state["executed_nodes"] = implementation_update["executed_nodes"]
    return state


def test_investigator_requires_a_specification() -> None:
    state: LinearWorkflowState = {
        "workflow_id": uuid4(),
        "user_request": "Investigate without a specification.",
        "attempt": 1,
        "executed_nodes": ("product_owner",),
    }

    with pytest.raises(ValueError, match="Investigator requires a TaskSpecification"):
        asyncio.run(investigator_node(state, runtime_for(MockAgentProvider())))


def test_implementer_requires_an_investigation() -> None:
    specification = TaskSpecification.model_validate(
        {
            "title": "Valid task",
            "objective": "Exercise implementer preconditions.",
            "context": "A test needs a specification.",
            "constraints": ["Stay offline."],
            "acceptance_criteria": [
                {
                    "criterion_id": "AC-001",
                    "description": "The node rejects missing investigation.",
                    "verification": "Run the test.",
                }
            ],
            "out_of_scope": [],
        }
    )
    state: LinearWorkflowState = {
        "workflow_id": uuid4(),
        "user_request": "Implement without an investigation.",
        "attempt": 1,
        "executed_nodes": ("product_owner", "investigator"),
        "task_specification": specification,
    }

    with pytest.raises(ValueError, match="Implementer requires an InvestigationReport"):
        asyncio.run(implementer_node(state, runtime_for(MockAgentProvider())))


def test_reviewer_requires_an_implementation() -> None:
    state = asyncio.run(state_before_implementation())

    with pytest.raises(ValueError, match="Reviewer requires an ImplementationReport"):
        asyncio.run(reviewer_node(state, runtime_for(MockAgentProvider())))


def test_final_summary_requires_an_approved_review() -> None:
    state = asyncio.run(state_before_review())
    provider = MockAgentProvider(scenario=MockScenario.REVIEW_REJECTED)
    response = asyncio.run(
        provider.execute(
            AgentRequest(
                workflow_id=state["workflow_id"],
                role=AgentRole.REVIEWER,
                stage=WorkflowStage.REVIEW,
                instruction="Produce a rejected review for final-summary validation.",
                expected_output_model=ReviewReport.__name__,
            )
        )
    )
    assert response.output is not None
    state["review_report"] = ReviewReport.model_validate(response.output)

    with pytest.raises(ValueError, match="final summary requires an approved review"):
        asyncio.run(final_summary_node(state, runtime_for(MockAgentProvider())))
