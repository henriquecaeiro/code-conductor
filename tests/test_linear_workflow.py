import asyncio
from typing import Any
from uuid import uuid4

from code_conductor.domain import TaskSpecification
from code_conductor.providers import create_agent_provider
from code_conductor.workflows import (
    LinearWorkflowContext,
    linear_workflow,
)


def run_linear_workflow(
    user_request: str,
) -> dict[str, Any]:
    provider = create_agent_provider("mock")

    return asyncio.run(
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
                "user_request": "Create a structured task specification.",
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
