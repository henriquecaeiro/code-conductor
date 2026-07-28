"""Artifact storage.

Content lives on the filesystem and metadata in the database. Keeping the bytes
out of the database keeps diffs and command output cheap to store and stream,
while the row keeps the hash and size that make an artifact verifiable.

Everything written here passes through secret redaction first: artifacts are
the one place raw provider output would otherwise be persisted verbatim.
"""

import hashlib
import os
import re
from pathlib import Path
from uuid import UUID

from code_conductor.domain.artifacts import ArtifactReference
from code_conductor.domain.enums import AgentRole, ArtifactType, EventSourceType
from code_conductor.persistence.repositories import ArtifactRepository
from code_conductor.providers.redaction import redact_secrets

ENV_ARTIFACTS_DIR = "CODE_CONDUCTOR_ARTIFACTS_DIR"
DEFAULT_ARTIFACTS_DIR = "./artifacts"

_SUFFIXES: dict[ArtifactType, str] = {
    ArtifactType.USER_REQUEST: "txt",
    ArtifactType.TASK_SPECIFICATION: "json",
    ArtifactType.INVESTIGATION_REPORT: "json",
    ArtifactType.IMPLEMENTATION_REPORT: "json",
    ArtifactType.REVIEW_REPORT: "json",
    ArtifactType.DIFF: "patch",
    ArtifactType.COMMAND_OUTPUT: "txt",
    ArtifactType.TEST_OUTPUT: "txt",
    ArtifactType.FINAL_SUMMARY: "json",
}

_CONTENT_TYPES: dict[str, str] = {
    "json": "application/json",
    "patch": "text/x-diff",
    "txt": "text/plain",
}

_SLUG = re.compile(r"[^a-z0-9]+")


def artifacts_directory(override: str | Path | None = None) -> Path:
    """Resolve where artifact content is written."""
    if override is not None:
        return Path(override)

    return Path(os.environ.get(ENV_ARTIFACTS_DIR) or DEFAULT_ARTIFACTS_DIR)


def _slug(value: str) -> str:
    return _SLUG.sub("-", value.lower()).strip("-") or "artifact"


class ArtifactStore:
    """Writes artifact content and records its metadata."""

    def __init__(self, root: str | Path | None = None) -> None:
        self._root = artifacts_directory(root)

    @property
    def root(self) -> Path:
        return self._root

    def _location(self, workflow_id: UUID, artifact_id: str, suffix: str) -> Path:
        return self._root / str(workflow_id) / f"{artifact_id}.{suffix}"

    def read(self, reference: ArtifactReference) -> str:
        """Return the stored content of an artifact."""
        path = Path(reference.location)

        if not path.is_absolute():
            path = (
                self._root.parent / path
                if path.parts[:1] == (self._root.name,)
                else Path(reference.location)
            )

        return path.read_text(encoding="utf-8")

    async def store(
        self,
        repository: ArtifactRepository,
        *,
        workflow_id: UUID,
        artifact_type: ArtifactType,
        content: str,
        created_by: EventSourceType = EventSourceType.SYSTEM,
        agent_role: AgentRole | None = None,
        label: str | None = None,
    ) -> ArtifactReference:
        """Write content to disk and record the artifact."""
        sanitized = redact_secrets(content)
        payload = sanitized.encode("utf-8")
        digest = hashlib.sha256(payload).hexdigest()

        suffix = _SUFFIXES.get(artifact_type, "txt")
        # The digest makes the id stable for identical content, so re-running a
        # step does not pile up duplicates of the same diff.
        artifact_id = f"artifact-{_slug(label or artifact_type.value)}-{digest[:12]}"

        existing = await repository.get(artifact_id)
        if existing is not None:
            return existing

        location = self._location(workflow_id, artifact_id, suffix)
        location.parent.mkdir(parents=True, exist_ok=True)
        location.write_bytes(payload)

        reference = ArtifactReference(
            artifact_id=artifact_id,
            workflow_id=workflow_id,
            artifact_type=artifact_type,
            created_by=created_by,
            agent_role=agent_role,
            location=str(location),
            content_type=_CONTENT_TYPES.get(suffix, "text/plain"),
            size_bytes=len(payload),
            sha256=digest,
        )

        return await repository.add(reference)
