"""Valid domain fixtures shared by the offline tests.

They are produced by the deterministic mock provider rather than hand-written,
so they always satisfy the real contracts: a change to a model's invariants
shows up here instead of silently rotting in a literal.
"""

import asyncio
from typing import Any
from uuid import UUID, uuid4

from code_conductor.domain.agents import AgentRequest
from code_conductor.domain.artifacts import ArtifactReference
from code_conductor.domain.enums import (
    AgentRole,
    ArtifactType,
    EventSourceType,
    WorkflowStage,
)
from code_conductor.domain.implementation import ImplementationReport
from code_conductor.domain.investigation import InvestigationReport
from code_conductor.domain.review import ReviewReport
from code_conductor.domain.specification import TaskSpecification
from code_conductor.domain.summary import FinalSummary
from code_conductor.providers.mock import MockAgentProvider, MockScenario

_STEPS = {
    "TaskSpecification": (AgentRole.PRODUCT_OWNER, WorkflowStage.PRODUCT_OWNER),
    "InvestigationReport": (AgentRole.INVESTIGATOR, WorkflowStage.INVESTIGATION),
    "ImplementationReport": (AgentRole.IMPLEMENTER, WorkflowStage.IMPLEMENTATION),
    "ReviewReport": (AgentRole.REVIEWER, WorkflowStage.REVIEW),
    "FinalSummary": (AgentRole.PRODUCT_OWNER, WorkflowStage.FINAL_SUMMARY),
}


def output(
    output_model: str,
    *,
    attempt: int = 1,
    scenario: MockScenario = MockScenario.SUCCESS,
) -> dict[str, Any]:
    """Return a valid payload for a contract, for a given attempt."""
    role, stage = _STEPS[output_model]
    provider = MockAgentProvider(scenario=scenario)
    response = asyncio.run(
        provider.execute(
            AgentRequest(
                workflow_id=uuid4(),
                role=role,
                stage=stage,
                instruction=f"Produce a {output_model} fixture for the test suite.",
                expected_output_model=output_model,
                attempt=attempt,
            )
        )
    )

    assert response.output is not None
    return dict(response.output)


def implementation_report(attempt: int = 1) -> ImplementationReport:
    return ImplementationReport.model_validate(
        output("ImplementationReport", attempt=attempt)
    )


def review_report(attempt: int = 1, *, rejected: bool = False) -> ReviewReport:
    payload = output(
        "ReviewReport",
        attempt=attempt,
        scenario=(
            MockScenario.REVIEW_REJECTED if rejected else MockScenario.REVIEW_APPROVED
        ),
    )

    return ReviewReport.model_validate(payload)


SUMMARY_ARTIFACT_ID = "artifact-final-summary-0001"


def final_summary(
    attempt: int = 1,
    *,
    artifact_ids: tuple[str, ...] = (SUMMARY_ARTIFACT_ID,),
) -> FinalSummary:
    # The aggregate cross-checks that a summary only references artifacts the
    # run actually produced, so the ids here must match `artifact_reference`.
    payload = output("FinalSummary", attempt=attempt)
    payload["artifact_ids"] = list(artifact_ids)

    return FinalSummary.model_validate(payload)


def artifact_reference(
    workflow_id: UUID,
    *,
    artifact_id: str = SUMMARY_ARTIFACT_ID,
    artifact_type: ArtifactType = ArtifactType.FINAL_SUMMARY,
) -> ArtifactReference:
    return ArtifactReference(
        artifact_id=artifact_id,
        workflow_id=workflow_id,
        artifact_type=artifact_type,
        created_by=EventSourceType.SYSTEM,
        location=f"artifacts/{artifact_id}.json",
        size_bytes=128,
    )


SPECIFICATION = TaskSpecification.model_validate(output("TaskSpecification"))
INVESTIGATION_REPORT = InvestigationReport.model_validate(output("InvestigationReport"))
IMPLEMENTATION_REPORT = implementation_report()
REVIEW_REPORT = review_report()
REJECTED_REVIEW = review_report(rejected=True)
SUMMARY = final_summary()
