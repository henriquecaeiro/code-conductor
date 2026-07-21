from datetime import UTC, datetime
from typing import Self
from uuid import UUID

from pydantic import Field, JsonValue, field_validator, model_validator

from code_conductor.domain.base import DomainModel
from code_conductor.domain.enums import (
    AgentRole,
    ArtifactType,
    EventSourceType,
)


def utc_now() -> datetime:
    return datetime.now(UTC)


class ArtifactReference(DomainModel):
    artifact_id: str = Field(
        pattern=r"^artifact-[a-z0-9][a-z0-9-]*$",
        max_length=200,
    )
    workflow_id: UUID
    artifact_type: ArtifactType
    created_at: datetime = Field(
        default_factory=utc_now,
    )
    created_by: EventSourceType
    agent_role: AgentRole | None = None
    location: str = Field(
        min_length=1,
        max_length=1_000,
    )
    content_type: str = Field(
        default="application/json",
        min_length=1,
        max_length=200,
    )
    size_bytes: int = Field(
        ge=0,
    )
    sha256: str | None = Field(
        default=None,
        pattern=r"^[a-f0-9]{64}$",
    )
    metadata: dict[str, JsonValue] = Field(
        default_factory=dict,
    )

    @field_validator("created_at")
    @classmethod
    def validate_created_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Artifact timestamps must include a timezone.")

        return value

    @model_validator(mode="after")
    def validate_creator(self) -> Self:
        if self.created_by is EventSourceType.AGENT and self.agent_role is None:
            raise ValueError(
                "An artifact created by an agent must include an agent role."
            )

        if self.created_by is not EventSourceType.AGENT and self.agent_role is not None:
            raise ValueError(
                "Only artifacts created by agents may include an agent role."
            )

        return self
