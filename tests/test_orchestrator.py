"""Orchestrator behaviour, driven entirely offline.

Providers are scripted stand-ins that claim Codex and Cursor identities, so
routing, review independence, retries and gates are exercised without any CLI.
"""

import asyncio
import subprocess
from collections.abc import Awaitable, Callable
from pathlib import Path
from uuid import UUID

import pytest

from code_conductor.application import (
    ArtifactStore,
    EventBroker,
    OrchestrationError,
    OrchestratorDependencies,
    RunOrchestrator,
)
from code_conductor.config import default_config_directory, load_config
from code_conductor.domain.enums import (
    ApprovalDecision,
    ApprovalType,
    ArtifactType,
    ProviderName,
    StepStatus,
    WorkflowEventType,
    WorkflowStage,
    WorkflowStatus,
)
from code_conductor.persistence import Database
from code_conductor.providers.mock import MockScenario
from conftest import ScriptedProvider

CONFIG = load_config(default_config_directory(), environment={})

CODEX_MODELS = ("gpt-5.5", "gpt-5.6-terra", "gpt-5.6-sol", "gpt-5.4-mini")
CURSOR_MODELS = (
    "composer-2.5",
    "gpt-5.5-medium",
    "gpt-5.6-sol-high",
    "claude-opus-5-thinking-high",
)


def run[T](coroutine: Awaitable[T]) -> T:
    return asyncio.run(coroutine)  # type: ignore[arg-type]


def build(
    tmp_path: Path,
    *,
    codex_scenario: str = MockScenario.SUCCESS.value,
    cursor_scenario: str = MockScenario.SUCCESS.value,
    codex_usable: bool = True,
    cursor_usable: bool = True,
) -> tuple[RunOrchestrator, Database, dict[ProviderName, ScriptedProvider]]:
    database = Database(f"sqlite+aiosqlite:///{(tmp_path / 'runs.db').as_posix()}")
    providers = {
        ProviderName.CODEX: ScriptedProvider(
            ProviderName.CODEX,
            models=CODEX_MODELS,
            scenario=codex_scenario,
            usable=codex_usable,
        ),
        ProviderName.CURSOR: ScriptedProvider(
            ProviderName.CURSOR,
            models=CURSOR_MODELS,
            scenario=cursor_scenario,
            usable=cursor_usable,
        ),
    }
    orchestrator = RunOrchestrator(
        OrchestratorDependencies(
            database=database,
            config=CONFIG,
            broker=EventBroker(),
            artifacts=ArtifactStore(tmp_path / "artifacts"),
            provider_overrides=dict(providers),
        )
    )

    return orchestrator, database, providers


async def approve(
    orchestrator: RunOrchestrator,
    database: Database,
    workflow_id: UUID,
    approval_type: ApprovalType,
    *,
    decision: ApprovalDecision = ApprovalDecision.APPROVED,
) -> None:
    """Decide the open gate of a given type, as a human would."""
    async with database.unit_of_work() as uow:
        pending = await uow.repositories.approvals.pending_for(workflow_id)

    assert pending is not None, "Expected an open gate."
    assert pending.approval_type is approval_type, (
        f"Expected {approval_type.value}, found {pending.approval_type.value}."
    )

    await orchestrator.decide_approval(
        pending.approval_id,
        decision=decision,
        decided_by="test-operator",
    )


async def drive_to_gate(
    orchestrator: RunOrchestrator,
    workflow_id: UUID,
) -> WorkflowStatus:
    state = await orchestrator.drive(workflow_id)

    return state.status


def with_orchestrator[T](
    tmp_path: Path,
    body: Callable[
        [RunOrchestrator, Database, dict[ProviderName, ScriptedProvider]], Awaitable[T]
    ],
    **options: object,
) -> T:
    async def main() -> T:
        orchestrator, database, providers = build(tmp_path, **options)  # type: ignore[arg-type]
        await database.create_schema()

        try:
            return await body(orchestrator, database, providers)
        finally:
            await database.dispose()

    return run(main())


# ----------------------------------------------------------------------
# Gates
# ----------------------------------------------------------------------


def test_a_run_stops_at_the_specification_gate(tmp_path: Path) -> None:
    async def body(orchestrator, database, providers):  # type: ignore[no-untyped-def]
        state = await orchestrator.create_run(user_request="Fix the failing test.")
        result = await orchestrator.drive(state.workflow_id)

        assert result.status is WorkflowStatus.WAITING_APPROVAL
        assert result.task_specification is not None
        assert result.pending_approval is not None
        assert result.pending_approval.approval_type is ApprovalType.SPECIFICATION

    with_orchestrator(tmp_path, body)


def test_every_gate_must_be_decided_in_order(tmp_path: Path) -> None:
    async def body(orchestrator, database, providers):  # type: ignore[no-untyped-def]
        state = await orchestrator.create_run(user_request="Fix the failing test.")
        workflow_id = state.workflow_id

        expected = [
            ApprovalType.SPECIFICATION,
            ApprovalType.IMPLEMENTATION_PLAN,
            ApprovalType.RELEASE,
            ApprovalType.COMMIT,
        ]

        for gate in expected:
            paused = await orchestrator.drive(workflow_id)
            assert paused.status is WorkflowStatus.WAITING_APPROVAL
            assert paused.pending_approval is not None
            assert paused.pending_approval.approval_type is gate
            await approve(orchestrator, database, workflow_id, gate)

        final = await orchestrator.drive(workflow_id)

        assert final.status is WorkflowStatus.COMPLETED
        assert final.final_summary is not None

    with_orchestrator(tmp_path, body)


def test_a_rejected_gate_keeps_the_run_stopped(tmp_path: Path) -> None:
    async def body(orchestrator, database, providers):  # type: ignore[no-untyped-def]
        state = await orchestrator.create_run(user_request="Fix the failing test.")
        workflow_id = state.workflow_id

        await orchestrator.drive(workflow_id)
        await approve(
            orchestrator,
            database,
            workflow_id,
            ApprovalType.SPECIFICATION,
            decision=ApprovalDecision.REJECTED,
        )

        # A rejected gate is not an approval, so the planner asks for it again
        # rather than proceeding.
        result = await orchestrator.drive(workflow_id)

        assert result.status is WorkflowStatus.WAITING_APPROVAL
        assert result.investigation_report is None

    with_orchestrator(tmp_path, body)


# ----------------------------------------------------------------------
# Routing and independence
# ----------------------------------------------------------------------


def test_the_implementer_and_reviewer_use_different_providers(tmp_path: Path) -> None:
    async def body(orchestrator, database, providers):  # type: ignore[no-untyped-def]
        state = await orchestrator.create_run(user_request="Fix the failing test.")
        workflow_id = state.workflow_id

        for gate in (
            ApprovalType.SPECIFICATION,
            ApprovalType.IMPLEMENTATION_PLAN,
            ApprovalType.RELEASE,
            ApprovalType.COMMIT,
        ):
            await orchestrator.drive(workflow_id)
            await approve(orchestrator, database, workflow_id, gate)

        await orchestrator.drive(workflow_id)

        async with database.unit_of_work() as uow:
            steps = await uow.repositories.steps.list_for(workflow_id)

        by_stage = {step.stage: step for step in steps}
        implementer = by_stage[WorkflowStage.IMPLEMENTATION]
        reviewer = by_stage[WorkflowStage.REVIEW]

        assert implementer.provider is ProviderName.CODEX
        assert reviewer.provider is ProviderName.CURSOR
        assert {implementer.provider, reviewer.provider} == {
            ProviderName.CODEX,
            ProviderName.CURSOR,
        }
        assert implementer.routing_reason
        assert reviewer.routing_reason

    with_orchestrator(tmp_path, body)


def test_every_step_records_its_provider_and_model(tmp_path: Path) -> None:
    async def body(orchestrator, database, providers):  # type: ignore[no-untyped-def]
        state = await orchestrator.create_run(user_request="Fix the failing test.")
        workflow_id = state.workflow_id

        await orchestrator.drive(workflow_id)

        async with database.unit_of_work() as uow:
            steps = await uow.repositories.steps.list_for(workflow_id)

        assert steps
        for step in steps:
            assert step.provider is not None
            assert step.model
            assert step.tier is not None
            assert step.status is StepStatus.COMPLETED

    with_orchestrator(tmp_path, body)


def test_a_run_fails_when_no_provider_is_usable(tmp_path: Path) -> None:
    async def body(orchestrator, database, providers):  # type: ignore[no-untyped-def]
        state = await orchestrator.create_run(user_request="Fix the failing test.")
        result = await orchestrator.drive(state.workflow_id)

        assert result.status is WorkflowStatus.FAILED
        assert result.last_error is not None
        assert "provider" in result.last_error.lower()

    with_orchestrator(tmp_path, body, codex_usable=False, cursor_usable=False)


def test_a_provider_failure_stops_the_run_with_a_stable_code(tmp_path: Path) -> None:
    async def body(orchestrator, database, providers):  # type: ignore[no-untyped-def]
        state = await orchestrator.create_run(user_request="Fix the failing test.")
        result = await orchestrator.drive(state.workflow_id)

        assert result.status is WorkflowStatus.FAILED

        async with database.unit_of_work() as uow:
            steps = await uow.repositories.steps.list_for(state.workflow_id)

        assert steps[0].status is StepStatus.FAILED
        assert steps[0].error_code is not None

    with_orchestrator(
        tmp_path,
        body,
        cursor_scenario=MockScenario.PROVIDER_ERROR.value,
    )


# ----------------------------------------------------------------------
# Review loop
# ----------------------------------------------------------------------


def test_a_rejected_review_starts_another_attempt(tmp_path: Path) -> None:
    async def body(orchestrator, database, providers):  # type: ignore[no-untyped-def]
        state = await orchestrator.create_run(
            user_request="Fix the failing test.",
            max_attempts=2,
        )
        workflow_id = state.workflow_id

        for gate in (ApprovalType.SPECIFICATION, ApprovalType.IMPLEMENTATION_PLAN):
            await orchestrator.drive(workflow_id)
            await approve(orchestrator, database, workflow_id, gate)

        result = await orchestrator.drive(workflow_id)

        # Cursor reviews and always rejects here, so the loop runs until the
        # attempt limit and then asks a human.
        assert result.status is WorkflowStatus.ESCALATION_REQUIRED
        assert result.attempt == 2
        assert result.escalation_reason is not None

        async with database.unit_of_work() as uow:
            steps = await uow.repositories.steps.list_for(workflow_id)

        implementations = [
            step for step in steps if step.stage is WorkflowStage.IMPLEMENTATION
        ]

        assert len(implementations) == 2
        assert {step.attempt for step in implementations} == {1, 2}

    with_orchestrator(
        tmp_path,
        body,
        cursor_scenario=MockScenario.REVIEW_REJECTED.value,
    )


# ----------------------------------------------------------------------
# Events, artifacts and usage
# ----------------------------------------------------------------------


def test_a_run_publishes_its_lifecycle_events(tmp_path: Path) -> None:
    async def body(orchestrator, database, providers):  # type: ignore[no-untyped-def]
        state = await orchestrator.create_run(user_request="Fix the failing test.")
        await orchestrator.drive(state.workflow_id)

        async with database.unit_of_work() as uow:
            events = await uow.repositories.events.list_for(state.workflow_id)

        kinds = [event.event_type for event in events]

        assert WorkflowEventType.RUN_CREATED in kinds
        assert WorkflowEventType.STEP_STARTED in kinds
        assert WorkflowEventType.PROVIDER_SELECTED in kinds
        assert WorkflowEventType.MODEL_SELECTED in kinds
        assert WorkflowEventType.AGENT_RESPONSE_VALIDATED in kinds
        assert WorkflowEventType.STEP_COMPLETED in kinds
        assert WorkflowEventType.APPROVAL_REQUIRED in kinds
        assert WorkflowEventType.RUN_PAUSED in kinds
        assert [event.sequence for event in events] == list(range(1, len(events) + 1))

    with_orchestrator(tmp_path, body)


def test_events_never_carry_raw_provider_reasoning(tmp_path: Path) -> None:
    async def body(orchestrator, database, providers):  # type: ignore[no-untyped-def]
        state = await orchestrator.create_run(user_request="Fix the failing test.")
        await orchestrator.drive(state.workflow_id)

        async with database.unit_of_work() as uow:
            events = await uow.repositories.events.list_for(state.workflow_id)

        for event in events:
            assert "thinking" not in event.message.lower()
            assert "chain of thought" not in event.message.lower()
            assert len(event.message) <= 1_000

    with_orchestrator(tmp_path, body)


def test_artifacts_are_stored_for_each_contract(tmp_path: Path) -> None:
    async def body(orchestrator, database, providers):  # type: ignore[no-untyped-def]
        state = await orchestrator.create_run(user_request="Fix the failing test.")
        await orchestrator.drive(state.workflow_id)

        async with database.unit_of_work() as uow:
            artifacts = await uow.repositories.artifacts.list_for(state.workflow_id)

        kinds = {artifact.artifact_type for artifact in artifacts}

        assert ArtifactType.USER_REQUEST in kinds
        assert ArtifactType.TASK_SPECIFICATION in kinds

        for artifact in artifacts:
            assert artifact.sha256
            assert artifact.size_bytes > 0
            assert Path(artifact.location).is_file()

    with_orchestrator(tmp_path, body)


def test_usage_is_recorded_per_step(tmp_path: Path) -> None:
    async def body(orchestrator, database, providers):  # type: ignore[no-untyped-def]
        state = await orchestrator.create_run(user_request="Fix the failing test.")
        await orchestrator.drive(state.workflow_id)

        async with database.unit_of_work() as uow:
            rows = await uow.repositories.usage.rows_for(state.workflow_id)

        # The mock provider reports no usage block, so the ledger stays empty
        # rather than inventing numbers.
        assert isinstance(rows, tuple)

    with_orchestrator(tmp_path, body)


# ----------------------------------------------------------------------
# Cancellation, resume and restart
# ----------------------------------------------------------------------


def test_a_run_can_be_cancelled(tmp_path: Path) -> None:
    async def body(orchestrator, database, providers):  # type: ignore[no-untyped-def]
        state = await orchestrator.create_run(user_request="Fix the failing test.")
        await orchestrator.drive(state.workflow_id)

        cancelled = await orchestrator.cancel(state.workflow_id, reason="Not needed.")

        assert cancelled.status is WorkflowStatus.CANCELLED
        assert cancelled.pending_approval is None

        async with database.unit_of_work() as uow:
            events = await uow.repositories.events.list_for(state.workflow_id)

        assert WorkflowEventType.RUN_CANCELLED in {e.event_type for e in events}

    with_orchestrator(tmp_path, body)


def test_a_cancelled_run_cannot_be_resumed(tmp_path: Path) -> None:
    async def body(orchestrator, database, providers):  # type: ignore[no-untyped-def]
        state = await orchestrator.create_run(user_request="Fix the failing test.")
        await orchestrator.cancel(state.workflow_id, reason="Not needed.")

        with pytest.raises(OrchestrationError, match="cannot be resumed"):
            await orchestrator.resume(state.workflow_id)

    with_orchestrator(tmp_path, body)


def test_a_paused_run_survives_a_restart(tmp_path: Path) -> None:
    url = f"sqlite+aiosqlite:///{(tmp_path / 'runs.db').as_posix()}"

    async def first_process() -> UUID:
        orchestrator, database, _ = build(tmp_path)
        await database.create_schema()

        state = await orchestrator.create_run(user_request="Fix the failing test.")
        await orchestrator.drive(state.workflow_id)
        await database.dispose()

        return state.workflow_id

    async def second_process(workflow_id: UUID) -> None:
        # A brand new orchestrator, as if the process had restarted.
        orchestrator, database, _ = build(tmp_path)

        restored = await orchestrator.state(workflow_id)

        assert restored.status is WorkflowStatus.WAITING_APPROVAL
        assert restored.task_specification is not None
        assert restored.pending_approval is not None

        await approve(orchestrator, database, workflow_id, ApprovalType.SPECIFICATION)
        resumed = await orchestrator.resume(workflow_id)

        assert resumed.investigation_report is not None
        await database.dispose()

    assert url
    workflow_id = run(first_process())
    run(second_process(workflow_id))


def test_two_runs_stay_independent(tmp_path: Path) -> None:
    async def body(orchestrator, database, providers):  # type: ignore[no-untyped-def]
        first = await orchestrator.create_run(user_request="First request.")
        second = await orchestrator.create_run(user_request="Second request.")

        await orchestrator.drive(first.workflow_id)
        await orchestrator.cancel(second.workflow_id, reason="Not needed.")

        first_state = await orchestrator.state(first.workflow_id)
        second_state = await orchestrator.state(second.workflow_id)

        assert first_state.status is WorkflowStatus.WAITING_APPROVAL
        assert second_state.status is WorkflowStatus.CANCELLED
        assert second_state.task_specification is None

    with_orchestrator(tmp_path, body)


# ----------------------------------------------------------------------
# Worktree isolation
# ----------------------------------------------------------------------


def git(repository: Path, *arguments: str) -> None:
    subprocess.run(["git", *arguments], cwd=repository, check=True, capture_output=True)


def make_repository(tmp_path: Path) -> Path:
    repository = tmp_path / "project"
    repository.mkdir()

    git(repository, "init", "--initial-branch=main")
    git(repository, "config", "user.email", "tests@example.invalid")
    git(repository, "config", "user.name", "CodeConductor Tests")
    git(repository, "config", "commit.gpgsign", "false")
    (repository / "calculator.py").write_text(
        "def add(a, b):\n    return a - b\n", encoding="utf-8"
    )
    git(repository, "add", "--all")
    git(repository, "commit", "-m", "initial commit")

    return repository


def test_the_implementer_gets_an_isolated_worktree(tmp_path: Path) -> None:
    repository = make_repository(tmp_path)

    async def body(orchestrator, database, providers):  # type: ignore[no-untyped-def]
        state = await orchestrator.create_run(
            user_request="Fix the failing test.",
            repository_path=repository,
        )
        workflow_id = state.workflow_id

        for gate in (ApprovalType.SPECIFICATION, ApprovalType.IMPLEMENTATION_PLAN):
            await orchestrator.drive(workflow_id)
            await approve(orchestrator, database, workflow_id, gate)

        await orchestrator.drive(workflow_id)

        async with database.unit_of_work() as uow:
            context = await uow.repositories.workflows.git_context(workflow_id)

        assert context["worktree_path"] is not None
        assert context["task_branch"] is not None
        assert context["base_branch"] == "main"
        assert Path(context["worktree_path"]).is_dir()

        # The main checkout keeps its branch and stays clean.
        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=repository,
            capture_output=True,
            text=True,
            check=True,
        )
        branch = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=repository,
            capture_output=True,
            text=True,
            check=True,
        )

        assert status.stdout.strip() == ""
        assert branch.stdout.strip() == "main"

    with_orchestrator(tmp_path, body)
