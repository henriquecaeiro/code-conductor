import asyncio
import subprocess
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from uuid import uuid4

import pytest

from code_conductor.domain.approvals import ApprovalRequest
from code_conductor.domain.artifacts import ArtifactReference
from code_conductor.domain.enums import (
    AgentRole,
    ApprovalDecision,
    ApprovalStatus,
    ApprovalType,
    ArtifactType,
    ErrorCode,
    EventSourceType,
    ModelTier,
    ProviderName,
    StepStatus,
    WorkflowEventType,
    WorkflowStage,
    WorkflowStatus,
)
from code_conductor.domain.events import WorkflowEvent
from code_conductor.domain.providers import ProviderSession, ProviderUsage
from code_conductor.domain.specification import TaskSpecification
from code_conductor.domain.state import WorkflowState
from code_conductor.domain.steps import StepRecord
from code_conductor.persistence import (
    ApprovalAlreadyDecidedError,
    ApprovalNotFoundError,
    Database,
    WorkflowNotFoundError,
)

SPECIFICATION = TaskSpecification.model_validate(
    {
        "title": "Fix the broken addition",
        "objective": "Make the failing arithmetic test pass.",
        "context": "The add function subtracts instead of adding.",
        "constraints": ["Do not modify the test file."],
        "acceptance_criteria": [
            {
                "criterion_id": "AC-001",
                "description": "The arithmetic test passes.",
                "verification": "Run the test suite.",
            }
        ],
        "out_of_scope": [],
    }
)


def run[T](coroutine: Awaitable[T]) -> T:
    return asyncio.run(coroutine)  # type: ignore[arg-type]


async def temporary_database(url: str = "sqlite+aiosqlite:///:memory:") -> Database:
    database = Database(url)
    await database.create_schema()

    return database


def with_database[T](
    body: Callable[[Database], Awaitable[T]],
    *,
    url: str = "sqlite+aiosqlite:///:memory:",
) -> T:
    async def main() -> T:
        database = await temporary_database(url)

        try:
            return await body(database)
        finally:
            await database.dispose()

    return run(main())


def new_step(workflow_id: object, **overrides: object) -> StepRecord:
    payload: dict[str, object] = {
        "workflow_id": workflow_id,
        "stage": WorkflowStage.PRODUCT_OWNER,
        "role": AgentRole.PRODUCT_OWNER,
        "status": StepStatus.RUNNING,
        "provider": ProviderName.CURSOR,
        "model": "composer-2.5",
        "tier": ModelTier.FAST,
        "routing_reason": "role product_owner defaults to tier fast",
    }
    payload.update(overrides)

    return StepRecord.model_validate(payload)


# ----------------------------------------------------------------------
# Workflow round trip
# ----------------------------------------------------------------------


def test_a_workflow_round_trips_through_storage() -> None:
    async def body(database: Database) -> None:
        state = WorkflowState(task_specification=SPECIFICATION)

        async with database.unit_of_work() as uow:
            await uow.repositories.workflows.create(
                state,
                user_request="Fix the failing arithmetic test.",
            )

        async with database.unit_of_work() as uow:
            stored = await uow.repositories.workflows.require(state.workflow_id)
            request = await uow.repositories.workflows.get_user_request(
                state.workflow_id
            )

        assert stored.workflow_id == state.workflow_id
        assert stored.status is WorkflowStatus.CREATED
        assert stored.task_specification == SPECIFICATION
        assert request == "Fix the failing arithmetic test."

    with_database(body)


def test_saving_an_unknown_workflow_is_refused() -> None:
    async def body(database: Database) -> None:
        async with database.unit_of_work() as uow:
            with pytest.raises(WorkflowNotFoundError):
                await uow.repositories.workflows.save(WorkflowState())

    with_database(body)


def test_workflows_can_be_listed_and_filtered() -> None:
    async def body(database: Database) -> None:
        async with database.unit_of_work() as uow:
            await uow.repositories.workflows.create(
                WorkflowState(status=WorkflowStatus.RUNNING), user_request="a"
            )
            await uow.repositories.workflows.create(
                WorkflowState(status=WorkflowStatus.CREATED), user_request="b"
            )

        async with database.unit_of_work() as uow:
            everything = await uow.repositories.workflows.list()
            running = await uow.repositories.workflows.list(
                status=WorkflowStatus.RUNNING
            )
            total = await uow.repositories.workflows.count()

        assert len(everything) == 2
        assert len(running) == 1
        assert running[0].status is WorkflowStatus.RUNNING
        assert total == 2

    with_database(body)


def test_two_workflows_stay_independent() -> None:
    async def body(database: Database) -> None:
        first = WorkflowState()
        second = WorkflowState()

        async with database.unit_of_work() as uow:
            await uow.repositories.workflows.create(first, user_request="first")
            await uow.repositories.workflows.create(second, user_request="second")
            await uow.repositories.steps.add(new_step(first.workflow_id))
            await uow.repositories.events.append(
                WorkflowEvent(
                    workflow_id=first.workflow_id,
                    sequence=1,
                    event_type=WorkflowEventType.RUN_CREATED,
                    source=EventSourceType.SYSTEM,
                    message="First run created.",
                )
            )

        async with database.unit_of_work() as uow:
            assert len(await uow.repositories.steps.list_for(first.workflow_id)) == 1
            assert len(await uow.repositories.steps.list_for(second.workflow_id)) == 0
            assert len(await uow.repositories.events.list_for(second.workflow_id)) == 0

    with_database(body)


def test_the_git_context_is_recoverable() -> None:
    async def body(database: Database) -> None:
        state = WorkflowState()

        async with database.unit_of_work() as uow:
            await uow.repositories.workflows.create(state, user_request="x")
            await uow.repositories.workflows.set_git_context(
                state.workflow_id,
                repository_path="C:/tmp/project",
                base_branch="main",
                task_branch="fix/add",
                worktree_path="C:/tmp/wt",
            )

        async with database.unit_of_work() as uow:
            context = await uow.repositories.workflows.git_context(state.workflow_id)

        assert context["task_branch"] == "fix/add"
        assert context["worktree_path"] == "C:/tmp/wt"
        assert context["commit_sha"] is None

    with_database(body)


# ----------------------------------------------------------------------
# Steps
# ----------------------------------------------------------------------


def test_a_step_is_stored_with_its_routing_decision() -> None:
    async def body(database: Database) -> None:
        state = WorkflowState()

        async with database.unit_of_work() as uow:
            await uow.repositories.workflows.create(state, user_request="x")
            step = new_step(state.workflow_id)
            await uow.repositories.steps.add(step)

        async with database.unit_of_work() as uow:
            stored = await uow.repositories.steps.list_for(state.workflow_id)

        assert len(stored) == 1
        assert stored[0].provider is ProviderName.CURSOR
        assert stored[0].model == "composer-2.5"
        assert stored[0].tier is ModelTier.FAST
        assert stored[0].routing_reason is not None

    with_database(body)


def test_a_running_step_is_reported_as_current() -> None:
    async def body(database: Database) -> None:
        state = WorkflowState()

        async with database.unit_of_work() as uow:
            await uow.repositories.workflows.create(state, user_request="x")
            step = new_step(state.workflow_id)
            await uow.repositories.steps.add(step)

        async with database.unit_of_work() as uow:
            current = await uow.repositories.steps.current(state.workflow_id)
            assert current is not None
            assert current.step_id == step.step_id

            await uow.repositories.steps.update(
                current.model_copy(update={"status": StepStatus.COMPLETED})
            )

        async with database.unit_of_work() as uow:
            assert await uow.repositories.steps.current(state.workflow_id) is None

    with_database(body)


def test_a_failed_step_keeps_its_error_code() -> None:
    async def body(database: Database) -> None:
        state = WorkflowState()

        async with database.unit_of_work() as uow:
            await uow.repositories.workflows.create(state, user_request="x")
            step = new_step(
                state.workflow_id,
                status=StepStatus.FAILED,
                error_code=ErrorCode.PROVIDER_USAGE_LIMIT,
                error_message="The plan limit was reached.",
            )
            await uow.repositories.steps.add(step)

        async with database.unit_of_work() as uow:
            stored = (await uow.repositories.steps.list_for(state.workflow_id))[0]

        assert stored.status is StepStatus.FAILED
        assert stored.error_code is ErrorCode.PROVIDER_USAGE_LIMIT

    with_database(body)


# ----------------------------------------------------------------------
# Events
# ----------------------------------------------------------------------


def test_event_sequences_are_assigned_by_storage() -> None:
    async def body(database: Database) -> None:
        state = WorkflowState()

        async with database.unit_of_work() as uow:
            await uow.repositories.workflows.create(state, user_request="x")

            for index in range(3):
                await uow.repositories.events.append(
                    WorkflowEvent(
                        workflow_id=state.workflow_id,
                        # The caller's value is deliberately wrong: storage owns
                        # the ordering.
                        sequence=99,
                        event_type=WorkflowEventType.STEP_STARTED,
                        source=EventSourceType.SYSTEM,
                        message=f"Step {index} started.",
                    )
                )

        async with database.unit_of_work() as uow:
            events = await uow.repositories.events.list_for(state.workflow_id)
            last = await uow.repositories.events.last_sequence(state.workflow_id)

        assert [event.sequence for event in events] == [1, 2, 3]
        assert last == 3

    with_database(body)


def test_events_can_be_replayed_from_a_cursor() -> None:
    async def body(database: Database) -> None:
        state = WorkflowState()

        async with database.unit_of_work() as uow:
            await uow.repositories.workflows.create(state, user_request="x")

            for index in range(5):
                await uow.repositories.events.append(
                    WorkflowEvent(
                        workflow_id=state.workflow_id,
                        sequence=1,
                        event_type=WorkflowEventType.STEP_STARTED,
                        source=EventSourceType.SYSTEM,
                        message=f"Event {index}.",
                    )
                )

        async with database.unit_of_work() as uow:
            resumed = await uow.repositories.events.list_for(
                state.workflow_id,
                after_sequence=3,
            )

        assert [event.sequence for event in resumed] == [4, 5]

    with_database(body)


# ----------------------------------------------------------------------
# Artifacts
# ----------------------------------------------------------------------


def test_artifacts_are_stored_with_their_metadata() -> None:
    async def body(database: Database) -> None:
        state = WorkflowState()
        artifact = ArtifactReference(
            artifact_id="artifact-diff-001",
            workflow_id=state.workflow_id,
            artifact_type=ArtifactType.DIFF,
            created_by=EventSourceType.SYSTEM,
            location="artifacts/diff-001.patch",
            content_type="text/x-diff",
            size_bytes=128,
            sha256="a" * 64,
        )

        async with database.unit_of_work() as uow:
            await uow.repositories.workflows.create(state, user_request="x")
            await uow.repositories.artifacts.add(artifact)

        async with database.unit_of_work() as uow:
            stored = await uow.repositories.artifacts.get("artifact-diff-001")
            listed = await uow.repositories.artifacts.list_for(state.workflow_id)

        assert stored == artifact
        assert len(listed) == 1
        assert listed[0].sha256 == "a" * 64

    with_database(body)


# ----------------------------------------------------------------------
# Approvals
# ----------------------------------------------------------------------


def approval_request(
    workflow_id: object, approval_type: ApprovalType
) -> ApprovalRequest:
    return ApprovalRequest(
        workflow_id=workflow_id,  # type: ignore[arg-type]
        approval_type=approval_type,
        stage=WorkflowStage.REVIEW,
        message=f"Please decide on the {approval_type.value}.",
    )


def test_an_approval_starts_pending_and_is_decided_once() -> None:
    async def body(database: Database) -> None:
        state = WorkflowState()
        request = approval_request(state.workflow_id, ApprovalType.COMMIT)

        async with database.unit_of_work() as uow:
            await uow.repositories.workflows.create(state, user_request="x")
            await uow.repositories.approvals.request(request, risks=("history",))

        async with database.unit_of_work() as uow:
            assert (
                await uow.repositories.approvals.status_of(request.approval_id)
                is ApprovalStatus.PENDING
            )
            assert (
                await uow.repositories.approvals.get_record(request.approval_id) is None
            )
            pending = await uow.repositories.approvals.pending_for(state.workflow_id)
            assert pending is not None

        async with database.unit_of_work() as uow:
            record = await uow.repositories.approvals.decide(
                request.approval_id,
                decision=ApprovalDecision.APPROVED,
                decided_by="operator",
                comment="Looks right.",
            )

        assert record.decision is ApprovalDecision.APPROVED
        assert record.decided_by == "operator"

        async with database.unit_of_work() as uow:
            with pytest.raises(ApprovalAlreadyDecidedError):
                await uow.repositories.approvals.decide(
                    request.approval_id,
                    decision=ApprovalDecision.REJECTED,
                    decided_by="operator",
                )

    with_database(body)


def test_only_an_approved_gate_authorizes_an_operation() -> None:
    async def body(database: Database) -> None:
        state = WorkflowState()
        commit = approval_request(state.workflow_id, ApprovalType.COMMIT)
        push = approval_request(state.workflow_id, ApprovalType.PUSH)

        async with database.unit_of_work() as uow:
            await uow.repositories.workflows.create(state, user_request="x")
            await uow.repositories.approvals.request(commit)
            await uow.repositories.approvals.request(push)
            await uow.repositories.approvals.decide(
                commit.approval_id,
                decision=ApprovalDecision.APPROVED,
                decided_by="operator",
            )
            await uow.repositories.approvals.decide(
                push.approval_id,
                decision=ApprovalDecision.REJECTED,
                decided_by="operator",
            )

        async with database.unit_of_work() as uow:
            approved_commit = await uow.repositories.approvals.approved_record(
                state.workflow_id, ApprovalType.COMMIT
            )
            approved_push = await uow.repositories.approvals.approved_record(
                state.workflow_id, ApprovalType.PUSH
            )

        assert approved_commit is not None
        assert approved_push is None

    with_database(body)


def test_deciding_an_unknown_approval_is_refused() -> None:
    async def body(database: Database) -> None:
        async with database.unit_of_work() as uow:
            with pytest.raises(ApprovalNotFoundError):
                await uow.repositories.approvals.decide(
                    uuid4(),
                    decision=ApprovalDecision.APPROVED,
                    decided_by="operator",
                )

    with_database(body)


# ----------------------------------------------------------------------
# Provider sessions and usage
# ----------------------------------------------------------------------


def test_provider_sessions_are_recorded_and_recovered() -> None:
    async def body(database: Database) -> None:
        state = WorkflowState()
        session = ProviderSession(
            session_id="thread-001",
            provider=ProviderName.CODEX,
            model="gpt-5.5",
            agent_role=AgentRole.IMPLEMENTER,
            workflow_id=state.workflow_id,
        )

        async with database.unit_of_work() as uow:
            await uow.repositories.workflows.create(state, user_request="x")
            await uow.repositories.sessions.record(session)
            # Recording the same session again must update, not duplicate.
            await uow.repositories.sessions.record(session)

        async with database.unit_of_work() as uow:
            sessions = await uow.repositories.sessions.list_for(state.workflow_id)
            latest = await uow.repositories.sessions.latest_for(
                state.workflow_id,
                provider=ProviderName.CODEX,
                agent_role=AgentRole.IMPLEMENTER.value,
            )

        assert len(sessions) == 1
        assert latest is not None
        assert latest.session_id == "thread-001"

    with_database(body)


def test_usage_is_accumulated_per_workflow() -> None:
    async def body(database: Database) -> None:
        state = WorkflowState()

        async with database.unit_of_work() as uow:
            await uow.repositories.workflows.create(state, user_request="x")

            for tokens in (100, 250):
                await uow.repositories.usage.record(
                    ProviderUsage(
                        provider=ProviderName.CODEX,
                        model="gpt-5.5",
                        duration_ms=1_000,
                        input_tokens=tokens,
                        output_tokens=10,
                    ),
                    workflow_id=state.workflow_id,
                    tier=ModelTier.BALANCED,
                )

        async with database.unit_of_work() as uow:
            usage = await uow.repositories.usage.list_for(state.workflow_id)
            rows = await uow.repositories.usage.rows_for(state.workflow_id)

        assert len(usage) == 2
        assert sum(entry.input_tokens or 0 for entry in usage) == 350
        assert rows[0].tier == ModelTier.BALANCED.value

    with_database(body)


# ----------------------------------------------------------------------
# Restart and migrations
# ----------------------------------------------------------------------


def test_state_survives_a_restart(tmp_path: Path) -> None:
    url = f"sqlite+aiosqlite:///{(tmp_path / 'restart.db').as_posix()}"
    workflow_id = uuid4()
    # A run paused right after the Product Owner: the specification exists and
    # the specification gate is open.
    pending = ApprovalRequest(
        workflow_id=workflow_id,
        approval_type=ApprovalType.SPECIFICATION,
        stage=WorkflowStage.INVESTIGATION,
        message="Approve the specification before the investigation starts.",
    )
    state = WorkflowState(
        workflow_id=workflow_id,
        status=WorkflowStatus.WAITING_APPROVAL,
        current_stage=WorkflowStage.INVESTIGATION,
        task_specification=SPECIFICATION,
        pending_approval=pending,
    )

    async def write() -> None:
        database = Database(url)
        await database.create_schema()

        async with database.unit_of_work() as uow:
            await uow.repositories.workflows.create(state, user_request="Fix the bug.")
            await uow.repositories.approvals.request(pending)
            await uow.repositories.steps.add(new_step(workflow_id))

        # Disposing the engine stands in for the process going away.
        await database.dispose()

    async def read() -> None:
        database = Database(url)

        async with database.unit_of_work() as uow:
            restored = await uow.repositories.workflows.require(workflow_id)
            steps = await uow.repositories.steps.list_for(workflow_id)

        await database.dispose()

        assert restored.status is WorkflowStatus.WAITING_APPROVAL
        assert restored.current_stage is WorkflowStage.INVESTIGATION
        assert restored.task_specification == SPECIFICATION
        assert restored.pending_approval is not None
        assert restored.pending_approval.approval_id == pending.approval_id
        assert len(steps) == 1

    run(write())
    run(read())


def test_a_decided_gate_is_restored_as_history(tmp_path: Path) -> None:
    url = f"sqlite+aiosqlite:///{(tmp_path / 'history.db').as_posix()}"
    workflow_id = uuid4()
    gate = ApprovalRequest(
        workflow_id=workflow_id,
        approval_type=ApprovalType.COMMIT,
        stage=WorkflowStage.REVIEW,
        message="Authorize the commit.",
    )

    async def body() -> None:
        database = Database(url)
        await database.create_schema()

        async with database.unit_of_work() as uow:
            await uow.repositories.workflows.create(
                WorkflowState(workflow_id=workflow_id), user_request="x"
            )
            await uow.repositories.approvals.request(gate)
            await uow.repositories.approvals.decide(
                gate.approval_id,
                decision=ApprovalDecision.APPROVED,
                decided_by="operator",
            )

        async with database.unit_of_work() as uow:
            restored = await uow.repositories.workflows.require(workflow_id)

        await database.dispose()

        # Once decided the gate leaves `pending_approval` and joins the history.
        assert restored.pending_approval is None
        assert len(restored.approval_history) == 1
        assert restored.approval_history[0].decision is ApprovalDecision.APPROVED

    run(body())


def alembic(tmp_path: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    environment = {
        **dict(__import__("os").environ),
        "CODE_CONDUCTOR_DATABASE_URL": (
            f"sqlite:///{(tmp_path / 'migrated.db').as_posix()}"
        ),
    }

    return subprocess.run(
        [sys.executable, "-m", "alembic", *arguments],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )


def test_migrations_run_on_an_empty_database(tmp_path: Path) -> None:
    result = alembic(tmp_path, "upgrade", "head")

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "migrated.db").is_file()


def test_migrations_are_idempotent(tmp_path: Path) -> None:
    assert alembic(tmp_path, "upgrade", "head").returncode == 0

    second = alembic(tmp_path, "upgrade", "head")
    current = alembic(tmp_path, "current")

    assert second.returncode == 0, second.stderr
    assert "0002" in current.stdout


def test_migrations_can_be_reverted(tmp_path: Path) -> None:
    assert alembic(tmp_path, "upgrade", "head").returncode == 0

    result = alembic(tmp_path, "downgrade", "base")

    assert result.returncode == 0, result.stderr
