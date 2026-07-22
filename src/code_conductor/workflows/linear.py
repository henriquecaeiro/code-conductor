from langgraph.graph import END, START, StateGraph

from code_conductor.workflows.state import LinearWorkflowState


def _record_execution(
    state: LinearWorkflowState,
    node_name: str,
) -> dict[str, tuple[str, ...]]:
    return {
        "executed_nodes": (
            *state["executed_nodes"],
            node_name,
        ),
    }


async def product_owner_node(
    state: LinearWorkflowState,
) -> dict[str, tuple[str, ...]]:
    return _record_execution(
        state,
        "product_owner",
    )


async def investigator_node(
    state: LinearWorkflowState,
) -> dict[str, tuple[str, ...]]:
    return _record_execution(
        state,
        "investigator",
    )


async def implementer_node(
    state: LinearWorkflowState,
) -> dict[str, tuple[str, ...]]:
    return _record_execution(
        state,
        "implementer",
    )


async def reviewer_node(
    state: LinearWorkflowState,
) -> dict[str, tuple[str, ...]]:
    return _record_execution(
        state,
        "reviewer",
    )


async def final_summary_node(
    state: LinearWorkflowState,
) -> dict[str, tuple[str, ...]]:
    return _record_execution(
        state,
        "final_summary",
    )


_builder = StateGraph(LinearWorkflowState)

_builder.add_node(
    "product_owner",
    product_owner_node,
)
_builder.add_node(
    "investigator",
    investigator_node,
)
_builder.add_node(
    "implementer",
    implementer_node,
)
_builder.add_node(
    "reviewer",
    reviewer_node,
)
_builder.add_node(
    "final_summary",
    final_summary_node,
)

_builder.add_edge(
    START,
    "product_owner",
)
_builder.add_edge(
    "product_owner",
    "investigator",
)
_builder.add_edge(
    "investigator",
    "implementer",
)
_builder.add_edge(
    "implementer",
    "reviewer",
)
_builder.add_edge(
    "reviewer",
    "final_summary",
)
_builder.add_edge(
    "final_summary",
    END,
)

linear_workflow = _builder.compile(
    name="code-conductor-linear-workflow",
)
