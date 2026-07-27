from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from code_conductor.domain import (
    AgentRequest,
    AgentRole,
    FinalSummary,
    ImplementationReport,
    InvestigationReport,
    ReviewReport,
    ReviewVerdict,
    TaskSpecification,
    WorkflowStage,
)
from code_conductor.providers import validate_agent_response
from code_conductor.workflows.state import (
    LinearWorkflowContext,
    LinearWorkflowState,
    LinearWorkflowUpdate,
)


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
        attempt=state["attempt"],
        metadata={
            "workflow": "linear",
            "node": "product_owner",
        },
    )

    response = await runtime.context.provider_for(request.role).execute(request)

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
    runtime: Runtime[LinearWorkflowContext],
) -> LinearWorkflowUpdate:
    specification = state.get("task_specification")

    if specification is None:
        raise ValueError("The Investigator requires a TaskSpecification.")

    request = AgentRequest(
        workflow_id=state["workflow_id"],
        role=AgentRole.INVESTIGATOR,
        stage=WorkflowStage.INVESTIGATION,
        instruction=(
            "Investigate the repository problem described by the "
            "approved task specification. Identify the root cause, "
            "collect evidence, propose an implementation plan and "
            "recommend the required tests.\n\n"
            f"Title: {specification.title}\n"
            f"Objective: {specification.objective}"
        ),
        expected_output_model=InvestigationReport.__name__,
        attempt=state["attempt"],
        metadata={
            "workflow": "linear",
            "node": "investigator",
            "task_specification_json": (specification.model_dump_json()),
        },
    )

    response = await runtime.context.provider_for(request.role).execute(request)

    validated_output = validate_agent_response(
        request,
        response,
    )

    if not isinstance(validated_output, InvestigationReport):
        raise TypeError("The Investigator must produce an InvestigationReport.")

    return {
        "investigation_report": validated_output,
        "executed_nodes": (
            *state["executed_nodes"],
            "investigator",
        ),
    }


async def implementer_node(
    state: LinearWorkflowState,
    runtime: Runtime[LinearWorkflowContext],
) -> LinearWorkflowUpdate:
    specification = state.get("task_specification")
    investigation = state.get("investigation_report")

    if specification is None:
        raise ValueError("The Implementer requires a TaskSpecification.")

    if investigation is None:
        raise ValueError("The Implementer requires an InvestigationReport.")

    attempt = state["attempt"]
    request = AgentRequest(
        workflow_id=state["workflow_id"],
        role=AgentRole.IMPLEMENTER,
        stage=WorkflowStage.IMPLEMENTATION,
        instruction=(
            "Implement the approved task according to the investigation. "
            "Report the simulated file changes, commands, tests, and diff "
            "reference. Do not modify real files.\n\n"
            f"Title: {specification.title}\n"
            f"Objective: {specification.objective}\n"
            f"Investigation summary: {investigation.summary}"
        ),
        expected_output_model=ImplementationReport.__name__,
        attempt=attempt,
        metadata={
            "workflow": "linear",
            "node": "implementer",
            "task_specification_json": specification.model_dump_json(),
            "investigation_report_json": investigation.model_dump_json(),
        },
    )

    response = await runtime.context.provider_for(request.role).execute(request)
    validated_output = validate_agent_response(request, response)

    if not isinstance(validated_output, ImplementationReport):
        raise TypeError("The Implementer must produce an ImplementationReport.")

    if validated_output.attempt != attempt:
        raise ValueError(
            "Implementation report attempt must match the workflow attempt."
        )

    return {
        "implementation_report": validated_output,
        "executed_nodes": (*state["executed_nodes"], "implementer"),
    }


async def reviewer_node(
    state: LinearWorkflowState,
    runtime: Runtime[LinearWorkflowContext],
) -> LinearWorkflowUpdate:
    specification = state.get("task_specification")
    investigation = state.get("investigation_report")
    implementation = state.get("implementation_report")

    if specification is None:
        raise ValueError("The Reviewer requires a TaskSpecification.")

    if investigation is None:
        raise ValueError("The Reviewer requires an InvestigationReport.")

    if implementation is None:
        raise ValueError("The Reviewer requires an ImplementationReport.")

    attempt = state["attempt"]
    if implementation.attempt != attempt:
        raise ValueError(
            "Implementation report attempt must match the workflow attempt."
        )

    request = AgentRequest(
        workflow_id=state["workflow_id"],
        role=AgentRole.REVIEWER,
        stage=WorkflowStage.REVIEW,
        instruction=(
            "Review the implementation against the task specification and "
            "investigation. Validate its simulated commands and tests.\n\n"
            f"Title: {specification.title}\n"
            f"Investigation summary: {investigation.summary}\n"
            f"Implementation summary: {implementation.summary}"
        ),
        expected_output_model=ReviewReport.__name__,
        attempt=attempt,
        input_artifact_ids=(implementation.diff_artifact_id,),
        metadata={
            "workflow": "linear",
            "node": "reviewer",
            "task_specification_json": specification.model_dump_json(),
            "investigation_report_json": investigation.model_dump_json(),
            "implementation_report_json": implementation.model_dump_json(),
        },
    )

    response = await runtime.context.provider_for(request.role).execute(request)
    validated_output = validate_agent_response(request, response)

    if not isinstance(validated_output, ReviewReport):
        raise TypeError("The Reviewer must produce a ReviewReport.")

    if validated_output.implementation_attempt != attempt:
        raise ValueError("Review report attempt must match the workflow attempt.")

    if validated_output.reviewed_diff_artifact_id != implementation.diff_artifact_id:
        raise ValueError("Review report must reference the implementation diff.")

    specification_criteria = {
        criterion.criterion_id for criterion in specification.acceptance_criteria
    }
    reviewed_criteria = {
        criterion.criterion_id for criterion in validated_output.acceptance_criteria
    }
    if reviewed_criteria != specification_criteria:
        raise ValueError("Review report must cover every acceptance criterion.")

    if validated_output.verdict is not ReviewVerdict.APPROVED:
        raise ValueError("The linear workflow requires an approved review.")

    return {
        "review_report": validated_output,
        "executed_nodes": (*state["executed_nodes"], "reviewer"),
    }


async def final_summary_node(
    state: LinearWorkflowState,
    runtime: Runtime[LinearWorkflowContext],
) -> LinearWorkflowUpdate:
    specification = state.get("task_specification")
    investigation = state.get("investigation_report")
    implementation = state.get("implementation_report")
    review = state.get("review_report")

    if specification is None:
        raise ValueError("The final summary requires a TaskSpecification.")

    if investigation is None:
        raise ValueError("The final summary requires an InvestigationReport.")

    if implementation is None:
        raise ValueError("The final summary requires an ImplementationReport.")

    if review is None:
        raise ValueError("The final summary requires a ReviewReport.")

    attempt = state["attempt"]
    if review.verdict is not ReviewVerdict.APPROVED:
        raise ValueError("The final summary requires an approved review.")

    if implementation.attempt != attempt or review.implementation_attempt != attempt:
        raise ValueError("Final summary inputs must match the workflow attempt.")

    request = AgentRequest(
        workflow_id=state["workflow_id"],
        role=AgentRole.PRODUCT_OWNER,
        stage=WorkflowStage.FINAL_SUMMARY,
        instruction=(
            "Summarize the completed, approved workflow for the user.\n\n"
            f"Title: {specification.title}\n"
            f"Investigation summary: {investigation.summary}\n"
            f"Implementation summary: {implementation.summary}\n"
            f"Review summary: {review.summary}"
        ),
        expected_output_model=FinalSummary.__name__,
        attempt=attempt,
        input_artifact_ids=(implementation.diff_artifact_id,),
        metadata={
            "workflow": "linear",
            "node": "final_summary",
            "task_specification_json": specification.model_dump_json(),
            "investigation_report_json": investigation.model_dump_json(),
            "implementation_report_json": implementation.model_dump_json(),
            "review_report_json": review.model_dump_json(),
        },
    )

    response = await runtime.context.provider_for(request.role).execute(request)
    validated_output = validate_agent_response(request, response)

    if not isinstance(validated_output, FinalSummary):
        raise TypeError("The Product Owner must produce a FinalSummary.")

    if validated_output.implementation_attempt != attempt:
        raise ValueError("Final summary attempt must match the workflow attempt.")

    return {
        "final_summary": validated_output,
        "executed_nodes": (*state["executed_nodes"], "final_summary"),
    }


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
