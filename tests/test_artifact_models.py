from datetime import datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from code_conductor.domain.artifacts import ArtifactReference
from code_conductor.domain.enums import (
    AgentRole,
    ArtifactType,
    EventSourceType,
)


def test_agent_artifact_contains_storage_reference() -> None:
    artifact = ArtifactReference(
        artifact_id="artifact-specification-001",
        workflow_id=uuid4(),
        artifact_type=ArtifactType.TASK_SPECIFICATION,
        created_by=EventSourceType.AGENT,
        agent_role=AgentRole.PRODUCT_OWNER,
        location=("artifacts/workflow-001/task-specification.json"),
        size_bytes=1_024,
        sha256="a" * 64,
        metadata={
            "validated": True,
        },
    )

    assert artifact.agent_role is AgentRole.PRODUCT_OWNER
    assert artifact.created_at.utcoffset() is not None

    payload = artifact.model_dump(mode="json")

    assert payload["artifact_type"] == "task_specification"
    assert payload["created_by"] == "agent"


def test_agent_artifact_requires_agent_role() -> None:
    with pytest.raises(
        ValidationError,
        match="must include an agent role",
    ):
        ArtifactReference(
            artifact_id="artifact-report-001",
            workflow_id=uuid4(),
            artifact_type=ArtifactType.INVESTIGATION_REPORT,
            created_by=EventSourceType.AGENT,
            location="artifacts/investigation.json",
            size_bytes=800,
        )


def test_non_agent_artifact_rejects_agent_role() -> None:
    with pytest.raises(
        ValidationError,
        match="Only artifacts created by agents",
    ):
        ArtifactReference(
            artifact_id="artifact-request-001",
            workflow_id=uuid4(),
            artifact_type=ArtifactType.USER_REQUEST,
            created_by=EventSourceType.USER,
            agent_role=AgentRole.PRODUCT_OWNER,
            location="artifacts/user-request.txt",
            content_type="text/plain",
            size_bytes=250,
        )


def test_artifact_rejects_invalid_identifier() -> None:
    with pytest.raises(ValidationError):
        ArtifactReference(
            artifact_id="INVALID ID",
            workflow_id=uuid4(),
            artifact_type=ArtifactType.DIFF,
            created_by=EventSourceType.TOOL,
            location="artifacts/change.diff",
            content_type="text/x-diff",
            size_bytes=500,
        )


def test_artifact_rejects_invalid_sha256() -> None:
    with pytest.raises(ValidationError):
        ArtifactReference(
            artifact_id="artifact-diff-001",
            workflow_id=uuid4(),
            artifact_type=ArtifactType.DIFF,
            created_by=EventSourceType.TOOL,
            location="artifacts/change.diff",
            content_type="text/x-diff",
            size_bytes=500,
            sha256="not-a-valid-sha256",
        )


def test_artifact_rejects_naive_timestamp() -> None:
    with pytest.raises(
        ValidationError,
        match="must include a timezone",
    ):
        ArtifactReference(
            artifact_id="artifact-diff-001",
            workflow_id=uuid4(),
            artifact_type=ArtifactType.DIFF,
            created_at=datetime(2026, 7, 21, 12, 0),
            created_by=EventSourceType.TOOL,
            location="artifacts/change.diff",
            content_type="text/x-diff",
            size_bytes=500,
        )
