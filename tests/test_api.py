"""API behaviour, driven entirely offline through scripted providers."""

import asyncio
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from code_conductor.api.dependencies import AppState, build_state
from code_conductor.application.artifacts import ArtifactStore
from code_conductor.config import default_config_directory, load_config
from code_conductor.domain.enums import ProviderName, WorkflowStatus
from code_conductor.main import create_app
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


def make_state(tmp_path: Path, **scenarios: str) -> AppState:
    state = build_state(
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'api.db').as_posix()}",
        config=CONFIG,
        artifacts_root=str(tmp_path / "artifacts"),
    )
    state.orchestrator._deps.artifacts = ArtifactStore(tmp_path / "artifacts")
    state.orchestrator._deps.provider_overrides.update(
        {
            ProviderName.CODEX: ScriptedProvider(
                ProviderName.CODEX,
                models=CODEX_MODELS,
                scenario=scenarios.get("codex", MockScenario.SUCCESS.value),
            ),
            ProviderName.CURSOR: ScriptedProvider(
                ProviderName.CURSOR,
                models=CURSOR_MODELS,
                scenario=scenarios.get("cursor", MockScenario.SUCCESS.value),
            ),
        }
    )

    return state


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(make_state(tmp_path))) as test_client:
        yield test_client


def create_run(client: TestClient, **payload: object) -> dict[str, Any]:
    body = {"user_request": "Fix the failing arithmetic test.", **payload}
    response = client.post("/api/v1/runs", json=body)

    assert response.status_code == 201, response.text

    created: dict[str, Any] = response.json()
    return created


def wait_for_gate(
    client: TestClient,
    run_id: str,
    *,
    attempts: int = 80,
) -> dict[str, Any]:
    """Poll until the background run stops at a gate or finishes."""
    for _ in range(attempts):
        detail: dict[str, Any] = client.get(f"/api/v1/runs/{run_id}").json()

        if detail["status"] in {
            WorkflowStatus.WAITING_APPROVAL.value,
            WorkflowStatus.COMPLETED.value,
            WorkflowStatus.FAILED.value,
            WorkflowStatus.CANCELLED.value,
            WorkflowStatus.ESCALATION_REQUIRED.value,
        }:
            return detail

        asyncio.run(asyncio.sleep(0.05))

    raise AssertionError("The run never reached a stable state.")


# ----------------------------------------------------------------------
# Health
# ----------------------------------------------------------------------


def test_health_reports_liveness(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_reports_storage_and_providers(client: TestClient) -> None:
    response = client.get("/ready")
    body = response.json()

    assert response.status_code == 200
    assert body["status"] == "ready"
    assert body["database"] is True
    assert {entry["provider"] for entry in body["providers"]} >= {"codex", "cursor"}


def test_the_openapi_document_describes_every_route(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]

    assert "/api/v1/runs" in paths
    assert "/api/v1/runs/{run_id}/events/stream" in paths
    assert "/api/v1/approvals/{approval_id}/approve" in paths
    assert "/api/v1/approvals/{approval_id}/reject" in paths


# ----------------------------------------------------------------------
# Run lifecycle
# ----------------------------------------------------------------------


def test_a_run_is_created_and_listed(client: TestClient) -> None:
    created = create_run(client, autostart=False)

    assert created["status"] == WorkflowStatus.CREATED.value
    assert created["attempt"] == 1

    listed = client.get("/api/v1/runs").json()

    assert [run["run_id"] for run in listed] == [created["run_id"]]


def test_an_invalid_payload_is_rejected(client: TestClient) -> None:
    response = client.post("/api/v1/runs", json={"user_request": "no"})
    body = response.json()

    assert response.status_code == 422
    assert body["code"] == "validation_error"
    assert body["details"]["errors"]


def test_an_unknown_repository_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/v1/runs",
        json={
            "user_request": "Fix the failing arithmetic test.",
            "repository_path": "C:/definitely/not/here",
        },
    )

    assert response.status_code == 422
    assert response.json()["code"] == "repository_not_found"


def test_an_unknown_run_returns_a_structured_error(client: TestClient) -> None:
    response = client.get(f"/api/v1/runs/{uuid4()}")
    body = response.json()

    assert response.status_code == 404
    assert body["code"] == "run_not_found"
    assert "message" in body


def test_a_run_stops_at_the_first_gate(client: TestClient) -> None:
    created = create_run(client)
    detail = wait_for_gate(client, created["run_id"])

    assert detail["status"] == WorkflowStatus.WAITING_APPROVAL.value
    assert detail["task_specification"] is not None
    assert detail["pending_approval"]["approval_type"] == "specification"
    assert detail["user_request"] == "Fix the failing arithmetic test."


def test_the_state_endpoint_exposes_steps_and_routing(client: TestClient) -> None:
    created = create_run(client)
    wait_for_gate(client, created["run_id"])

    body = client.get(f"/api/v1/runs/{created['run_id']}/state").json()

    assert body["steps"]
    first = body["steps"][0]
    assert first["provider"] in {"codex", "cursor"}
    assert first["model"]
    assert first["tier"]
    assert first["routing_reason"]
    assert body["pending_approval"] is not None


# ----------------------------------------------------------------------
# Approvals
# ----------------------------------------------------------------------


def test_a_gate_can_be_approved_and_the_run_continues(client: TestClient) -> None:
    created = create_run(client)
    run_id = created["run_id"]
    detail = wait_for_gate(client, run_id)
    approval_id = detail["pending_approval"]["approval_id"]

    response = client.post(
        f"/api/v1/approvals/{approval_id}/approve",
        json={"decided_by": "operator"},
    )

    assert response.status_code == 200

    following = wait_for_gate(client, run_id)

    assert following["pending_approval"]["approval_type"] == "implementation_plan"
    assert following["investigation_report"] is not None


def test_a_gate_can_be_rejected_and_the_run_stays_stopped(client: TestClient) -> None:
    created = create_run(client)
    run_id = created["run_id"]
    detail = wait_for_gate(client, run_id)
    approval_id = detail["pending_approval"]["approval_id"]

    response = client.post(
        f"/api/v1/approvals/{approval_id}/reject",
        json={"decided_by": "operator", "comment": "Scope is wrong."},
    )

    assert response.status_code == 200

    approvals = client.get(f"/api/v1/runs/{run_id}/approvals").json()
    rejected = [entry for entry in approvals if entry["status"] == "rejected"]

    assert len(rejected) == 1
    assert rejected[0]["comment"] == "Scope is wrong."
    assert rejected[0]["decided_by"] == "operator"


def test_a_gate_is_decided_only_once(client: TestClient) -> None:
    created = create_run(client)
    detail = wait_for_gate(client, created["run_id"])
    approval_id = detail["pending_approval"]["approval_id"]

    assert (
        client.post(f"/api/v1/approvals/{approval_id}/approve", json={}).status_code
        == 200
    )

    second = client.post(f"/api/v1/approvals/{approval_id}/reject", json={})

    assert second.status_code == 409
    assert second.json()["code"] == "approval_already_decided"


def test_an_unknown_approval_returns_a_structured_error(client: TestClient) -> None:
    response = client.post(f"/api/v1/approvals/{uuid4()}/approve", json={})

    assert response.status_code == 404
    assert response.json()["code"] == "approval_not_found"


def test_an_approval_can_be_read_back(client: TestClient) -> None:
    created = create_run(client)
    detail = wait_for_gate(client, created["run_id"])
    approval_id = detail["pending_approval"]["approval_id"]

    body = client.get(f"/api/v1/approvals/{approval_id}").json()

    assert body["status"] == "pending"
    assert body["approval_type"] == "specification"
    assert body["run_id"] == created["run_id"]


# ----------------------------------------------------------------------
# Cancellation and resume
# ----------------------------------------------------------------------


def test_a_run_can_be_cancelled(client: TestClient) -> None:
    created = create_run(client)
    run_id = created["run_id"]
    wait_for_gate(client, run_id)

    response = client.post(
        f"/api/v1/runs/{run_id}/cancel",
        json={"reason": "No longer needed."},
    )

    assert response.status_code == 200
    assert response.json()["status"] == WorkflowStatus.CANCELLED.value


def test_a_cancelled_run_cannot_be_resumed(client: TestClient) -> None:
    created = create_run(client)
    run_id = created["run_id"]
    wait_for_gate(client, run_id)
    client.post(f"/api/v1/runs/{run_id}/cancel", json={})

    response = client.post(f"/api/v1/runs/{run_id}/resume")

    assert response.status_code == 409
    assert response.json()["code"] == "run_not_resumable"


def test_a_paused_run_can_be_resumed(client: TestClient) -> None:
    created = create_run(client)
    run_id = created["run_id"]
    detail = wait_for_gate(client, run_id)
    client.post(
        f"/api/v1/approvals/{detail['pending_approval']['approval_id']}/approve",
        json={},
    )
    wait_for_gate(client, run_id)

    response = client.post(f"/api/v1/runs/{run_id}/resume")

    assert response.status_code == 200


# ----------------------------------------------------------------------
# Events, artifacts, usage
# ----------------------------------------------------------------------


def test_events_are_listed_and_pageable(client: TestClient) -> None:
    created = create_run(client)
    run_id = created["run_id"]
    wait_for_gate(client, run_id)

    events = client.get(f"/api/v1/runs/{run_id}/events").json()

    assert events
    assert [event["sequence"] for event in events] == list(range(1, len(events) + 1))
    assert events[0]["event_type"] == "run_created"

    later = client.get(f"/api/v1/runs/{run_id}/events?after=2").json()

    assert all(event["sequence"] > 2 for event in later)


def test_the_event_stream_replays_and_closes(client: TestClient) -> None:
    created = create_run(client)
    run_id = created["run_id"]
    wait_for_gate(client, run_id)
    client.post(f"/api/v1/runs/{run_id}/cancel", json={})

    with client.stream("GET", f"/api/v1/runs/{run_id}/events/stream") as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        body = "".join(response.iter_text())

    # The run is already cancelled, so the stream replays and ends by itself.
    assert "event: run_created" in body
    assert "event: run_cancelled" in body
    assert "id: 1" in body


def test_the_event_stream_resumes_from_a_cursor(client: TestClient) -> None:
    created = create_run(client)
    run_id = created["run_id"]
    wait_for_gate(client, run_id)
    client.post(f"/api/v1/runs/{run_id}/cancel", json={})

    with client.stream(
        "GET",
        f"/api/v1/runs/{run_id}/events/stream",
        headers={"Last-Event-ID": "3"},
    ) as response:
        body = "".join(response.iter_text())

    sequences = [
        int(line.removeprefix("id: "))
        for line in body.splitlines()
        if line.startswith("id: ")
    ]

    assert sequences
    assert min(sequences) == 4


def test_streamed_events_are_valid_json(client: TestClient) -> None:
    created = create_run(client)
    run_id = created["run_id"]
    wait_for_gate(client, run_id)
    client.post(f"/api/v1/runs/{run_id}/cancel", json={})

    with client.stream("GET", f"/api/v1/runs/{run_id}/events/stream") as response:
        body = "".join(response.iter_text())

    payloads = [
        json.loads(line.removeprefix("data: "))
        for line in body.splitlines()
        if line.startswith("data: ")
    ]

    assert payloads
    for payload in payloads:
        assert "message" in payload
        assert "event_type" in payload
        assert "sequence" in payload


def test_artifacts_are_listed_with_hashes(client: TestClient) -> None:
    created = create_run(client)
    run_id = created["run_id"]
    wait_for_gate(client, run_id)

    artifacts = client.get(f"/api/v1/runs/{run_id}/artifacts").json()

    assert artifacts
    for artifact in artifacts:
        assert artifact["sha256"]
        assert artifact["size_bytes"] > 0
        assert artifact["artifact_id"].startswith("artifact-")


def test_usage_reports_the_configured_limits(client: TestClient) -> None:
    created = create_run(client)
    run_id = created["run_id"]
    wait_for_gate(client, run_id)

    usage = client.get(f"/api/v1/runs/{run_id}/usage").json()

    assert usage["run_id"] == run_id
    assert usage["maximum_provider_calls"] >= 1
    assert usage["maximum_premium_calls"] >= 0
    # The scripted provider reports no cost, and none is invented.
    assert usage["total_cost_usd"] is None


# ----------------------------------------------------------------------
# Persistence across a restart
# ----------------------------------------------------------------------


def test_a_run_survives_an_application_restart(tmp_path: Path) -> None:
    with TestClient(create_app(make_state(tmp_path))) as first:
        created = create_run(first)
        run_id = created["run_id"]
        detail = wait_for_gate(first, run_id)
        approval_id = detail["pending_approval"]["approval_id"]

    # A brand new application object over the same database file.
    with TestClient(create_app(make_state(tmp_path))) as second:
        restored = second.get(f"/api/v1/runs/{run_id}").json()

        assert restored["status"] == WorkflowStatus.WAITING_APPROVAL.value
        assert restored["task_specification"] is not None
        assert restored["pending_approval"]["approval_id"] == approval_id

        events = second.get(f"/api/v1/runs/{run_id}/events").json()
        assert events

        response = second.post(f"/api/v1/approvals/{approval_id}/approve", json={})
        assert response.status_code == 200

        following = wait_for_gate(second, run_id)
        assert following["investigation_report"] is not None


def test_two_runs_are_independent(client: TestClient) -> None:
    first = create_run(client, user_request="First request to handle.")
    second = create_run(client, user_request="Second request to handle.")

    wait_for_gate(client, first["run_id"])
    client.post(f"/api/v1/runs/{second['run_id']}/cancel", json={})

    first_detail = client.get(f"/api/v1/runs/{first['run_id']}").json()
    second_detail = client.get(f"/api/v1/runs/{second['run_id']}").json()

    assert first_detail["status"] == WorkflowStatus.WAITING_APPROVAL.value
    assert second_detail["status"] == WorkflowStatus.CANCELLED.value
    assert first_detail["user_request"] != second_detail["user_request"]
