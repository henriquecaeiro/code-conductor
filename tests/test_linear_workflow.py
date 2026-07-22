import asyncio

from code_conductor.workflows import linear_workflow


def test_linear_workflow_executes_nodes_in_order() -> None:
    result = asyncio.run(
        linear_workflow.ainvoke(
            {
                "user_request": (
                    "Remove duplicated municipality records from the invoice endpoint."
                ),
                "executed_nodes": (),
            }
        )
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

    result = asyncio.run(
        linear_workflow.ainvoke(
            {
                "user_request": user_request,
                "executed_nodes": (),
            }
        )
    )

    assert result["user_request"] == user_request


def test_linear_workflow_can_run_more_than_once() -> None:
    first_result = asyncio.run(
        linear_workflow.ainvoke(
            {
                "user_request": "First workflow execution.",
                "executed_nodes": (),
            }
        )
    )

    second_result = asyncio.run(
        linear_workflow.ainvoke(
            {
                "user_request": "Second workflow execution.",
                "executed_nodes": (),
            }
        )
    )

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
