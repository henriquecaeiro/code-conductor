from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from code_conductor.domain import (
    AgentRequest,
    AgentRole,
    TaskSpecification,
    WorkflowStage,
)
from code_conductor.providers import validate_agent_response
from code_conductor.workflows.state import (
    LinearWorkflowContext,
    LinearWorkflowState,
    LinearWorkflowUpdate,
)


def _record_execution(
    state: LinearWorkflowState,
    node_name: str,
) -> LinearWorkflowUpdate:
    return {
        "executed_nodes": (
            *state["executed_nodes"],
            node_name,
        ),
    }


async def product_owner_node(
    state: LinearWorkflowState,
    runtime: Runtime[LinearWorkflowContext],
) -> LinearWorkflowUpdate:
    request = AgentRequest(
        workflow_id=state["workflow_id"],
        role=AgentRole.PRODUCT_OWNER,
        stage=WorkflowStage.PRODUCT_OWNER,
        instruction=(
            "Create a structured task specification for the "
            "following user request:\n\n"
            f"{state['user_request']}"
        ),
        expected_output_model=TaskSpecification.__name__,
        metadata={
            "workflow": "linear",
            "node": "product_owner",
        },
    )

    response = await runtime.context.provider.execute(request)

    validated_output = validate_agent_response(
        request,
        response,
    )

    if not isinstance(validated_output, TaskSpecification):
        raise TypeError("The Product Owner must produce a TaskSpecification.")

    return {
        "task_specification": validated_output,
        "executed_nodes": (
            *state["executed_nodes"],
            "product_owner",
        ),
    }


async def investigator_node(
    state: LinearWorkflowState,
) -> LinearWorkflowUpdate:
    return _record_execution(
        state,
        "investigator",
    )


async def implementer_node(
    state: LinearWorkflowState,
) -> LinearWorkflowUpdate:
    return _record_execution(
        state,
        "implementer",
    )


async def reviewer_node(
    state: LinearWorkflowState,
) -> LinearWorkflowUpdate:
    return _record_execution(
        state,
        "reviewer",
    )


async def final_summary_node(
    state: LinearWorkflowState,
) -> LinearWorkflowUpdate:
    return _record_execution(
        state,
        "final_summary",
    )


_builder = StateGraph(
    LinearWorkflowState,
    context_schema=LinearWorkflowContext,
)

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
