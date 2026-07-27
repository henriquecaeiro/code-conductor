import asyncio
import json
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from code_conductor.domain import (
    AgentRequest,
    AgentResponse,
    AgentRole,
    FinalSummary,
    ImplementationReport,
    InvestigationReport,
    ProviderName,
    ReviewReport,
    TaskSpecification,
    WorkflowStage,
)
from code_conductor.providers import MockAgentProvider
from code_conductor.providers.codex import CodexCliProvider
from code_conductor.workflows import LinearWorkflowContext, linear_workflow
from conftest import fake_cli_sequence, provider_settings

# The order the linear workflow asks for its contracts.
WORKFLOW_STEPS = (
    (AgentRole.PRODUCT_OWNER, WorkflowStage.PRODUCT_OWNER, "TaskSpecification"),
    (AgentRole.INVESTIGATOR, WorkflowStage.INVESTIGATION, "InvestigationReport"),
    (AgentRole.IMPLEMENTER, WorkflowStage.IMPLEMENTATION, "ImplementationReport"),
    (AgentRole.REVIEWER, WorkflowStage.REVIEW, "ReviewReport"),
    (AgentRole.PRODUCT_OWNER, WorkflowStage.FINAL_SUMMARY, "FinalSummary"),
)


def contract_payloads() -> list[dict[str, Any]]:
    """Reuse the deterministic fixtures as realistic provider payloads."""
    provider = MockAgentProvider()
    payloads: list[dict[str, Any]] = []

    for role, stage, output_model in WORKFLOW_STEPS:
        response = asyncio.run(
            provider.execute(
                AgentRequest(
                    workflow_id=uuid4(),
                    role=role,
                    stage=stage,
                    instruction=f"Produce a {output_model} for the workflow test.",
                    expected_output_model=output_model,
                )
            )
        )
        assert response.output is not None
        payloads.append(dict(response.output))

    return payloads


def codex_event_stream(payload: dict[str, Any], *, index: int) -> str:
    """Render a payload as the Codex CLI event stream that carries it."""
    return "\n".join(
        [
            json.dumps({"type": "thread.started", "thread_id": f"thread-{index}"}),
            json.dumps({"type": "turn.started"}),
            json.dumps(
                {
                    "type": "item.completed",
                    "item": {
                        "id": f"item-{index}",
                        "type": "agent_message",
                        "text": json.dumps(payload),
                    },
                }
            ),
            json.dumps(
                {
                    "type": "turn.completed",
                    "usage": {"input_tokens": 100, "output_tokens": 20},
                }
            ),
        ]
    )


def cli_provider(tmp_path: Path, name: str = "workflow-codex") -> CodexCliProvider:
    """A Codex provider whose CLI replays one contract payload per call."""
    responses = [
        codex_event_stream(payload, index=index)
        for index, payload in enumerate(contract_payloads())
    ]

    return CodexCliProvider(
        provider_settings(
            ProviderName.CODEX,
            command=fake_cli_sequence(tmp_path, responses, name=name),
            allowed_models=("gpt-5.6-terra",),
            default_model="gpt-5.6-terra",
        )
    )


def run_workflow(context: LinearWorkflowContext) -> dict[str, Any]:
    result: dict[str, Any] = asyncio.run(
        linear_workflow.ainvoke(
            {
                "workflow_id": uuid4(),
                "user_request": "Fix the failing arithmetic test.",
                "attempt": 1,
                "executed_nodes": (),
            },
            context=context,
        )
    )

    return result


def test_the_workflow_runs_on_a_cli_provider(tmp_path: Path) -> None:
    # Proves the CLI provider family drives the orchestrator, not just the
    # in-process mock, without contacting a real vendor CLI.
    result = run_workflow(LinearWorkflowContext(provider=cli_provider(tmp_path)))

    assert isinstance(result["task_specification"], TaskSpecification)
    assert isinstance(result["investigation_report"], InvestigationReport)
    assert isinstance(result["implementation_report"], ImplementationReport)
    assert isinstance(result["review_report"], ReviewReport)
    assert isinstance(result["final_summary"], FinalSummary)
    assert result["executed_nodes"] == (
        "product_owner",
        "investigator",
        "implementer",
        "reviewer",
        "final_summary",
    )


class RecordingProvider(MockAgentProvider):
    """A mock provider that reports a chosen identity and records its calls."""

    def __init__(self, name: ProviderName) -> None:
        super().__init__()
        self._identity = name
        self.roles: list[AgentRole] = []

    @property
    def name(self) -> ProviderName:
        return self._identity

    async def execute(self, request: AgentRequest) -> AgentResponse:
        self.roles.append(request.role)
        return await super().execute(request)


def test_each_role_runs_on_its_assigned_provider() -> None:
    implementer = RecordingProvider(ProviderName.CLAUDE)
    reviewer = RecordingProvider(ProviderName.CODEX)
    default = RecordingProvider(ProviderName.CURSOR)

    context = LinearWorkflowContext(
        provider=default,
        providers={
            AgentRole.IMPLEMENTER: implementer,
            AgentRole.REVIEWER: reviewer,
        },
    )

    run_workflow(context)

    assert implementer.roles == [AgentRole.IMPLEMENTER]
    assert reviewer.roles == [AgentRole.REVIEWER]
    # The Product Owner runs twice: the specification and the final summary.
    assert default.roles == [
        AgentRole.PRODUCT_OWNER,
        AgentRole.INVESTIGATOR,
        AgentRole.PRODUCT_OWNER,
    ]


def test_review_independence_is_reported() -> None:
    independent = LinearWorkflowContext(
        provider=RecordingProvider(ProviderName.CURSOR),
        providers={
            AgentRole.IMPLEMENTER: RecordingProvider(ProviderName.CLAUDE),
            AgentRole.REVIEWER: RecordingProvider(ProviderName.CODEX),
        },
    )
    correlated = LinearWorkflowContext(provider=RecordingProvider(ProviderName.CLAUDE))

    assert independent.is_independent_review() is True
    assert correlated.is_independent_review() is False


def test_a_single_provider_still_serves_every_role() -> None:
    provider = RecordingProvider(ProviderName.MOCK)

    run_workflow(LinearWorkflowContext(provider=provider))

    assert len(provider.roles) == 5


@pytest.mark.parametrize("role", list(AgentRole))
def test_an_unassigned_role_falls_back_to_the_default(role: AgentRole) -> None:
    default = RecordingProvider(ProviderName.MOCK)
    context = LinearWorkflowContext(provider=default)

    assert context.provider_for(role) is default
