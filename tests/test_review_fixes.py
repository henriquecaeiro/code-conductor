"""Regressions for defects found by the independent review.

Each test here corresponds to a finding an outside reviewer raised against the
MVP. They are grouped so the reason they exist stays visible.
"""

import asyncio
import subprocess
from collections.abc import Awaitable
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from code_conductor.api.dependencies import AppState, build_state
from code_conductor.api.sse import event_stream
from code_conductor.application.artifacts import ArtifactStore
from code_conductor.application.events import EventBroker, EventPublisher
from code_conductor.config import default_config_directory, load_config
from code_conductor.domain.enums import (
    ApprovalType,
    ErrorCode,
    EventSourceType,
    ProviderName,
    WorkflowEventType,
    WorkflowStatus,
)
from code_conductor.domain.events import WorkflowEvent
from code_conductor.domain.state import WorkflowState
from code_conductor.git import WorktreeManager
from code_conductor.persistence import Database
from conftest import ScriptedProvider

CONFIG = load_config(default_config_directory(), environment={})

CODEX_MODELS = ("gpt-5.5", "gpt-5.6-terra", "gpt-5.6-sol", "gpt-5.4-mini")
CURSOR_MODELS = ("composer-2.5", "gpt-5.5-medium", "gpt-5.6-sol-high")


def run[T](coroutine: Awaitable[T]) -> T:
    return asyncio.run(coroutine)  # type: ignore[arg-type]


def make_state(tmp_path: Path) -> AppState:
    state = build_state(
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'fixes.db').as_posix()}",
        config=CONFIG,
        artifacts_root=str(tmp_path / "artifacts"),
    )
    state.orchestrator._deps.artifacts = ArtifactStore(tmp_path / "artifacts")
    state.orchestrator._deps.provider_overrides.update(
        {
            ProviderName.CODEX: ScriptedProvider(
                ProviderName.CODEX, models=CODEX_MODELS
            ),
            ProviderName.CURSOR: ScriptedProvider(
                ProviderName.CURSOR, models=CURSOR_MODELS
            ),
        }
    )

    return state


def git(repository: Path, *arguments: str) -> str:
    return subprocess.run(
        ["git", *arguments],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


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


# ----------------------------------------------------------------------
# Finding: the reviewer provider was recomputed instead of read back
# ----------------------------------------------------------------------


def test_the_reviewer_avoids_the_provider_recorded_on_the_step(
    tmp_path: Path,
) -> None:
    """Independence must follow what ran, not a rerun of the router.

    Rerunning the router with reconstructed inputs can yield a different
    provider, which would let review land on the one that wrote the code.
    """
    from code_conductor.domain.enums import AgentRole, StepStatus, WorkflowStage
    from code_conductor.domain.steps import StepRecord

    async def body() -> None:
        state = make_state(tmp_path)
        await state.database.create_schema()
        run_state = WorkflowState()

        async with state.database.unit_of_work() as uow:
            await uow.repositories.workflows.create(run_state, user_request="x")
            await uow.repositories.steps.add(
                StepRecord(
                    workflow_id=run_state.workflow_id,
                    stage=WorkflowStage.IMPLEMENTATION,
                    role=AgentRole.IMPLEMENTER,
                    status=StepStatus.COMPLETED,
                    # Deliberately the provider the router would NOT pick.
                    provider=ProviderName.CURSOR,
                    model="gpt-5.5-medium",
                )
            )

        recorded = await state.orchestrator._implementer_provider(run_state.workflow_id)

        assert recorded is ProviderName.CURSOR
        await state.close()

    run(body())


# ----------------------------------------------------------------------
# Finding: an agent could commit on its own
# ----------------------------------------------------------------------


def test_a_commit_made_by_an_agent_is_detected(tmp_path: Path) -> None:
    repository = make_repository(tmp_path)
    manager = WorktreeManager(repository)

    async def body() -> None:
        handle = await manager.create(
            branch="feat/agent",
            path=tmp_path / "wt",
        )

        assert await manager.commits_ahead(handle) == 0

        # Stand in for an agent running `git commit` inside its worktree.
        (handle.path / "calculator.py").write_text(
            "def add(a, b):\n    return a + b\n", encoding="utf-8"
        )
        git(handle.path, "add", "--all")
        git(handle.path, "commit", "-m", "agent commit")

        assert await manager.commits_ahead(handle) == 1
        assert len(await manager.head_sha(handle)) == 40

    run(body())


def test_the_orchestrator_refuses_an_agent_commit(tmp_path: Path) -> None:
    repository = make_repository(tmp_path)

    async def body() -> None:
        state = make_state(tmp_path)
        await state.database.create_schema()
        run_state = WorkflowState()
        manager = WorktreeManager(repository)
        handle = await manager.create(branch="feat/agent", path=tmp_path / "wt")

        (handle.path / "calculator.py").write_text(
            "def add(a, b):\n    return a + b\n", encoding="utf-8"
        )
        git(handle.path, "add", "--all")
        git(handle.path, "commit", "-m", "agent commit")

        async with state.database.unit_of_work() as uow:
            await uow.repositories.workflows.create(
                run_state,
                user_request="x",
                repository_path=str(repository),
            )
            await uow.repositories.workflows.set_git_context(
                run_state.workflow_id,
                base_branch=handle.base_branch,
                task_branch=handle.branch,
                worktree_path=str(handle.path),
            )

        violation = await state.orchestrator._agent_created_a_commit(
            run_state.workflow_id
        )

        assert violation is not None
        assert "may not commit" in violation
        await state.close()

    run(body())


# ----------------------------------------------------------------------
# Finding: events were broadcast before their transaction committed
# ----------------------------------------------------------------------


def test_a_rolled_back_event_is_never_broadcast(tmp_path: Path) -> None:
    async def body() -> None:
        database = Database(
            f"sqlite+aiosqlite:///{(tmp_path / 'rollback.db').as_posix()}"
        )
        await database.create_schema()
        broker = EventBroker()
        run_state = WorkflowState()

        async with database.unit_of_work() as uow:
            await uow.repositories.workflows.create(run_state, user_request="x")

        subscription = broker.subscribe(run_state.workflow_id)

        with pytest.raises(RuntimeError, match="deliberate"):
            async with database.unit_of_work() as uow:
                outbox: list[WorkflowEvent] = []
                publisher = EventPublisher(
                    uow.repositories.events,
                    broker,
                    outbox=outbox,
                )

                def broadcast() -> None:
                    for event in outbox:
                        broker.publish(event)

                uow.after_commit.append(broadcast)
                await publisher.publish(
                    workflow_id=run_state.workflow_id,
                    event_type=WorkflowEventType.STEP_STARTED,
                    message="This transaction will roll back.",
                )
                raise RuntimeError("deliberate")

        assert await subscription.next_event(timeout=0.2) is None

        async with database.unit_of_work() as uow:
            stored = await uow.repositories.events.list_for(run_state.workflow_id)

        assert stored == ()
        subscription.close()
        await database.dispose()

    run(body())


# ----------------------------------------------------------------------
# Finding: waiting on the subscription with a timeout killed the stream
# ----------------------------------------------------------------------


def test_a_subscription_survives_a_heartbeat_timeout() -> None:
    async def body() -> None:
        broker = EventBroker()
        workflow_id = uuid4()
        subscription = broker.subscribe(workflow_id)

        # Two consecutive timeouts must both simply return None. Cancelling an
        # async generator here used to end the stream after the first one.
        assert await subscription.next_event(timeout=0.05) is None
        assert await subscription.next_event(timeout=0.05) is None
        assert broker.subscriber_count(workflow_id) == 1

        subscription.close()

        assert broker.subscriber_count(workflow_id) == 0

    run(body())


def test_the_stream_keeps_sending_heartbeats_while_idle(tmp_path: Path) -> None:
    async def body() -> None:
        state = make_state(tmp_path)
        await state.database.create_schema()
        run_state = WorkflowState()

        async with state.database.unit_of_work() as uow:
            await uow.repositories.workflows.create(run_state, user_request="x")
            await uow.repositories.events.append(
                _event(run_state.workflow_id, "Run created.")
            )

        stream = event_stream(
            state,
            run_state.workflow_id,
            cursor=0,
            heartbeat_seconds=0.05,
        )

        first = await stream.__anext__()
        beats = [await stream.__anext__() for _ in range(3)]

        await stream.aclose()
        await state.close()

        assert first.startswith("id: 1")
        # An idle stream used to close after its first heartbeat.
        assert beats == [": heartbeat\n\n"] * 3

    run(body())


def _event(workflow_id: UUID, message: str) -> WorkflowEvent:
    return WorkflowEvent(
        workflow_id=workflow_id,
        sequence=1,
        event_type=WorkflowEventType.RUN_CREATED,
        source=EventSourceType.SYSTEM,
        message=message,
    )


# ----------------------------------------------------------------------
# Finding: a dropped live event advanced the cursor past it
# ----------------------------------------------------------------------


def test_a_dropped_event_is_recovered_from_storage(tmp_path: Path) -> None:
    async def body() -> None:
        state = make_state(tmp_path)
        await state.database.create_schema()
        run_state = WorkflowState()

        async with state.database.unit_of_work() as uow:
            await uow.repositories.workflows.create(run_state, user_request="x")
            for index in range(4):
                await uow.repositories.events.append(
                    _event(run_state.workflow_id, f"Event {index}.")
                )

        # Start the stream at 1, so 2..4 exist in storage but never arrive live.
        stream = event_stream(
            state,
            run_state.workflow_id,
            cursor=1,
            heartbeat_seconds=0.05,
        )

        frames = [await stream.__anext__() for _ in range(3)]
        await stream.aclose()
        await state.close()

        sequences = [
            int(line.removeprefix("id: "))
            for frame in frames
            for line in frame.splitlines()
            if line.startswith("id: ")
        ]

        assert sequences == [2, 3, 4]

    run(body())


# ----------------------------------------------------------------------
# Finding: the commit transition was not crash-idempotent
# ----------------------------------------------------------------------


def test_an_existing_commit_is_recognised_instead_of_retried(
    tmp_path: Path,
) -> None:
    """A crash after committing must not fail the run on the next attempt."""
    repository = make_repository(tmp_path)
    manager = WorktreeManager(repository)

    async def body() -> None:
        handle = await manager.create(branch="feat/done", path=tmp_path / "wt")
        (handle.path / "calculator.py").write_text(
            "def add(a, b):\n    return a + b\n", encoding="utf-8"
        )
        git(handle.path, "add", "--all")
        git(handle.path, "commit", "-m", "already committed")

        # This is exactly the state a resume finds: nothing to commit, but the
        # branch already moved past its base.
        assert await manager.has_changes(handle) is False
        assert await manager.commits_ahead(handle) == 1

        sha = await manager.head_sha(handle)

        assert len(sha) == 40

    run(body())


# ----------------------------------------------------------------------
# Finding: persisted error text was not redacted
# ----------------------------------------------------------------------


def test_a_secret_in_an_error_is_redacted_before_storage(tmp_path: Path) -> None:
    async def body() -> None:
        state = make_state(tmp_path)
        await state.database.create_schema()
        run_state = WorkflowState()

        async with state.database.unit_of_work() as uow:
            await uow.repositories.workflows.create(run_state, user_request="x")

        failed = await state.orchestrator._fail_run(
            run_state.workflow_id,
            RuntimeError("boom ANTHROPIC_API_KEY=super-secret-value"),
        )

        assert failed.status is WorkflowStatus.FAILED
        assert failed.last_error is not None
        assert "super-secret-value" not in failed.last_error
        assert "[REDACTED]" in failed.last_error
        await state.close()

    run(body())


def test_a_secret_in_an_event_message_is_redacted(tmp_path: Path) -> None:
    async def body() -> None:
        database = Database(
            f"sqlite+aiosqlite:///{(tmp_path / 'events.db').as_posix()}"
        )
        await database.create_schema()
        run_state = WorkflowState()

        async with database.unit_of_work() as uow:
            await uow.repositories.workflows.create(run_state, user_request="x")
            publisher = EventPublisher(uow.repositories.events, EventBroker())
            stored = await publisher.publish(
                workflow_id=run_state.workflow_id,
                event_type=WorkflowEventType.STEP_COMPLETED,
                message="failed with OPENAI_API_KEY=sk-not-a-real-key-value",
            )

        assert "sk-not-a-real-key-value" not in stored.message
        assert "[REDACTED]" in stored.message
        await database.dispose()

    run(body())


# ----------------------------------------------------------------------
# Finding: rejecting a gate left the run without a driver
# ----------------------------------------------------------------------


def test_rejecting_a_gate_leaves_the_run_resumable(tmp_path: Path) -> None:
    async def body() -> None:
        state = make_state(tmp_path)
        await state.database.create_schema()

        created = await state.orchestrator.create_run(user_request="Fix the bug.")
        await state.orchestrator.drive(created.workflow_id)

        async with state.database.unit_of_work() as uow:
            pending = await uow.repositories.approvals.pending_for(created.workflow_id)

        assert pending is not None

        from code_conductor.domain.enums import ApprovalDecision

        after = await state.orchestrator.decide_approval(
            pending.approval_id,
            decision=ApprovalDecision.REJECTED,
            decided_by="operator",
        )

        # The run is runnable again: the planner will reopen the same gate
        # rather than leaving the run stranded.
        assert after.status is WorkflowStatus.RUNNING
        resumed = await state.orchestrator.drive(created.workflow_id)

        assert resumed.status is WorkflowStatus.WAITING_APPROVAL
        assert resumed.pending_approval is not None
        assert resumed.pending_approval.approval_type is ApprovalType.SPECIFICATION
        await state.close()

    run(body())


def test_error_codes_stay_within_the_stable_vocabulary() -> None:
    from code_conductor.application.orchestrator import _stable_error_code

    assert _stable_error_code("provider_error") is ErrorCode.PROVIDER_UNAVAILABLE
    assert _stable_error_code(None) is ErrorCode.PROVIDER_UNAVAILABLE
    assert _stable_error_code("process_timeout") is ErrorCode.PROCESS_TIMEOUT
