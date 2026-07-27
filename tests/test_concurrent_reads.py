"""Reading a run while it advances must never expose an impossible state.

A run is assembled from several tables. If those reads are not isolated from
each other, a GET can combine an old run row with a newer gate and produce a
state the domain rightly refuses — for example `current_stage=implementation`
with no investigation report.

These tests poll aggressively against a run that is genuinely moving, which is
the only way to catch that.
"""

import asyncio
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from code_conductor.api.dependencies import AppState, build_state
from code_conductor.application.artifacts import ArtifactStore
from code_conductor.config import default_config_directory, load_config
from code_conductor.domain.enums import ProviderName, WorkflowStage, WorkflowStatus
from code_conductor.domain.state import WorkflowState
from code_conductor.main import create_app
from code_conductor.persistence import Database
from code_conductor.persistence.models import WorkflowRow
from conftest import ScriptedProvider

CONFIG = load_config(default_config_directory(), environment={})

CODEX_MODELS = ("gpt-5.5", "gpt-5.6-terra", "gpt-5.6-sol", "gpt-5.4-mini")
CURSOR_MODELS = ("composer-2.5", "gpt-5.5-medium", "gpt-5.6-sol-high")

# A stage may only be reported once the report that stage depends on exists.
REQUIRED_REPORT: dict[str, str] = {
    WorkflowStage.INVESTIGATION.value: "task_specification",
    WorkflowStage.IMPLEMENTATION.value: "investigation_report",
    WorkflowStage.REVIEW.value: "implementation_report",
}

STABLE = {
    WorkflowStatus.WAITING_APPROVAL.value,
    WorkflowStatus.COMPLETED.value,
    WorkflowStatus.FAILED.value,
    WorkflowStatus.CANCELLED.value,
    WorkflowStatus.ESCALATION_REQUIRED.value,
}


def make_state(tmp_path: Path) -> AppState:
    state = build_state(
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'race.db').as_posix()}",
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


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(make_state(tmp_path))) as test_client:
        yield test_client


def assert_representable(detail: dict[str, Any]) -> None:
    """A payload must never claim a stage its own reports cannot support."""
    stage = detail["current_stage"]
    required = REQUIRED_REPORT.get(stage)

    if required is not None:
        assert detail[required] is not None, (
            f"stage {stage} exposed without {required}: "
            f"{json.dumps({k: bool(v) for k, v in detail.items() if k.endswith('report') or k == 'task_specification'})}"
        )

    pending = detail.get("pending_approval")

    if pending is not None:
        assert detail["status"] == WorkflowStatus.WAITING_APPROVAL.value
        assert pending["stage"] == stage


def poll_until_gate(
    client: TestClient,
    run_id: str,
    *,
    max_polls: int = 4_000,
) -> dict[str, Any]:
    """Hammer the read path while the run advances in the background.

    The polling is deliberately tight and unthrottled: the defect this guards
    against only appears when a read interleaves with a transition.
    """
    for _ in range(max_polls):
        response = client.get(f"/api/v1/runs/{run_id}")

        assert response.status_code == 200, (
            f"read failed with {response.status_code}: {response.text}"
        )

        detail: dict[str, Any] = response.json()
        assert_representable(detail)

        if detail["status"] in STABLE:
            return detail

    raise AssertionError("The run never reached a stable state.")


def create_run(client: TestClient) -> str:
    response = client.post(
        "/api/v1/runs",
        json={"user_request": "Fix the failing arithmetic test."},
    )

    assert response.status_code == 201, response.text

    return str(response.json()["run_id"])


def approve(client: TestClient, approval_id: str) -> None:
    response = client.post(
        f"/api/v1/approvals/{approval_id}/approve",
        json={"decided_by": "race-test"},
    )

    assert response.status_code == 200, response.text


# ----------------------------------------------------------------------
# The reported failure
# ----------------------------------------------------------------------


@pytest.mark.parametrize("attempt", range(6))
def test_reading_a_run_while_it_advances_never_exposes_an_impossible_state(
    client: TestClient,
    attempt: int,
) -> None:
    """Create, approve, then poll hard until the next gate appears.

    This is the exact sequence that produced
    "Workflow stage implementation requires an investigation report".
    """
    run_id = create_run(client)

    first = poll_until_gate(client, run_id)

    assert first["status"] == WorkflowStatus.WAITING_APPROVAL.value
    assert first["pending_approval"]["approval_type"] == "specification"
    assert first["task_specification"] is not None

    approve(client, first["pending_approval"]["approval_id"])

    second = poll_until_gate(client, run_id)

    assert second["status"] == WorkflowStatus.WAITING_APPROVAL.value
    assert second["pending_approval"]["approval_type"] == "implementation_plan"
    # The gate that follows the specification is the one that guards editing,
    # so the investigation must exist by the time it is offered.
    assert second["investigation_report"] is not None
    assert second["current_stage"] == WorkflowStage.IMPLEMENTATION.value


def test_every_gate_is_reached_while_polling_hard(client: TestClient) -> None:
    """Walk the whole run, reading aggressively between every decision."""
    run_id = create_run(client)
    seen: list[str] = []

    for _ in range(4):
        detail = poll_until_gate(client, run_id)

        if detail["status"] != WorkflowStatus.WAITING_APPROVAL.value:
            break

        pending = detail["pending_approval"]
        seen.append(pending["approval_type"])
        approve(client, pending["approval_id"])

    final = poll_until_gate(client, run_id)

    assert seen == [
        "specification",
        "implementation_plan",
        "release",
        "commit",
    ]
    assert final["status"] == WorkflowStatus.COMPLETED.value
    assert final["final_summary"] is not None


def test_the_other_read_endpoints_stay_consistent_while_advancing(
    client: TestClient,
) -> None:
    """State, events and approvals must not 500 while a run moves either."""
    run_id = create_run(client)
    first = poll_until_gate(client, run_id)
    approve(client, first["pending_approval"]["approval_id"])

    for _ in range(400):
        for path in ("state", "events", "approvals", "artifacts", "usage"):
            response = client.get(f"/api/v1/runs/{run_id}/{path}")

            assert response.status_code == 200, (
                f"{path} failed with {response.status_code}: {response.text}"
            )

        detail = client.get(f"/api/v1/runs/{run_id}").json()
        assert_representable(detail)

        if detail["status"] in STABLE:
            break

    state = client.get(f"/api/v1/runs/{run_id}/state").json()

    assert state["steps"]
    assert all(step["provider"] for step in state["steps"])


def test_two_runs_advancing_together_do_not_lose_data(client: TestClient) -> None:
    """Concurrent runs must keep their own reports and gates."""
    first = create_run(client)
    second = create_run(client)

    for run_id in (first, second):
        detail = poll_until_gate(client, run_id)
        approve(client, detail["pending_approval"]["approval_id"])

    first_detail = poll_until_gate(client, first)
    second_detail = poll_until_gate(client, second)

    for detail in (first_detail, second_detail):
        assert detail["investigation_report"] is not None
        assert detail["pending_approval"]["approval_type"] == "implementation_plan"

    assert first_detail["run_id"] != second_detail["run_id"]

    listed = client.get("/api/v1/runs").json()

    assert {run["run_id"] for run in listed} == {first, second}


# ----------------------------------------------------------------------
# The mechanisms behind the failure
# ----------------------------------------------------------------------


def test_reads_inside_one_unit_of_work_see_one_snapshot(tmp_path: Path) -> None:
    """Two reads in a transaction must not see two different commits.

    The SQLite driver does not open a transaction for a SELECT on its own, so
    without explicit transaction control the aggregate could be built from rows
    that never existed together.
    """

    async def body() -> None:
        database = Database(
            f"sqlite+aiosqlite:///{(tmp_path / 'snapshot.db').as_posix()}"
        )
        await database.create_schema()
        state = WorkflowState()

        async with database.unit_of_work() as uow:
            await uow.repositories.workflows.create(state, user_request="x")

        query = select(WorkflowRow.status).where(
            WorkflowRow.workflow_id == str(state.workflow_id)
        )

        async def write_running() -> None:
            async with database.unit_of_work() as writer:
                row = await writer.session.get(WorkflowRow, str(state.workflow_id))
                assert row is not None
                row.status = WorkflowStatus.RUNNING.value

        async with database.unit_of_work() as reader:
            first = (await reader.session.execute(query)).scalar_one()

            # A concurrent writer races the reader. It cannot land inside the
            # reader's transaction: it waits for it to finish.
            writer_task = asyncio.create_task(write_running())
            await asyncio.sleep(0.05)

            second = (await reader.session.execute(query)).scalar_one()

        await writer_task

        assert first == second, "the reader saw two different snapshots"

        async with database.unit_of_work() as uow:
            after = (await uow.session.execute(query)).scalar_one()

        # The write did land — it was serialized, not lost.
        assert after == WorkflowStatus.RUNNING.value

        await database.dispose()

    asyncio.run(body())


def test_reading_a_run_never_writes_to_storage(tmp_path: Path) -> None:
    """Reconciliation happens in memory, never back onto the row."""

    async def body() -> None:
        database = Database(
            f"sqlite+aiosqlite:///{(tmp_path / 'readonly.db').as_posix()}"
        )
        await database.create_schema()
        state = WorkflowState()

        async with database.unit_of_work() as uow:
            await uow.repositories.workflows.create(state, user_request="x")
            row = await uow.session.get(WorkflowRow, str(state.workflow_id))
            assert row is not None
            # Marked as waiting with no gate to wait for: the case the reader
            # reconciles.
            row.status = WorkflowStatus.WAITING_APPROVAL.value

        async with database.unit_of_work() as uow:
            assembled = await uow.repositories.workflows.require(state.workflow_id)

        async with database.unit_of_work() as uow:
            row = await uow.session.get(WorkflowRow, str(state.workflow_id))
            assert row is not None
            stored = row.status

        # The caller sees a runnable aggregate, but storage is untouched.
        assert assembled.status is WorkflowStatus.RUNNING
        assert stored == WorkflowStatus.WAITING_APPROVAL.value

        await database.dispose()

    asyncio.run(body())
