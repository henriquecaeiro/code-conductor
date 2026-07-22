import asyncio
from typing import Any, cast
from uuid import uuid4

from code_conductor.domain import (
    InvestigationReport,
    TaskSpecification,
)
from code_conductor.providers import create_agent_provider
from code_conductor.workflows import (
    LinearWorkflowContext,
    linear_workflow,
)


def run_linear_workflow(
    user_request: str,
) -> dict[str, Any]:
    provider = create_agent_provider("mock")

    result = asyncio.run(
        linear_workflow.ainvoke(
            {
                "workflow_id": uuid4(),
                "user_request": user_request,
                "executed_nodes": (),
            },
            context=LinearWorkflowContext(
                provider=provider,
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
