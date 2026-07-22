from typing import Self
from uuid import UUID, uuid4

from pydantic import Field, JsonValue, model_validator

from code_conductor.domain.base import DomainModel
from code_conductor.domain.enums import AgentRole, WorkflowStage

_ALLOWED_STAGES_BY_ROLE: dict[
    AgentRole,
    frozenset[WorkflowStage],
] = {
    AgentRole.PRODUCT_OWNER: frozenset(
        {
            WorkflowStage.PRODUCT_OWNER,
            WorkflowStage.FINAL_SUMMARY,
        }
    ),
    AgentRole.INVESTIGATOR: frozenset(
        {
            WorkflowStage.INVESTIGATION,
        }
    ),
    AgentRole.IMPLEMENTER: frozenset(
        {
            WorkflowStage.IMPLEMENTATION,
        }
    ),
    AgentRole.REVIEWER: frozenset(
        {
            WorkflowStage.REVIEW,
        }
    ),
}


class AgentRequest(DomainModel):
    request_id: UUID = Field(
        default_factory=uuid4,
    )
    workflow_id: UUID
    role: AgentRole
    stage: WorkflowStage
    instruction: str = Field(
        min_length=10,
        max_length=5_000,
    )
    expected_output_model: str = Field(
        min_length=1,
        max_length=200,
    )
    attempt: int = Field(
        default=1,
        ge=1,
    )
    timeout_seconds: int = Field(
        default=300,
        ge=1,
        le=3_600,
    )
    input_artifact_ids: tuple[str, ...] = Field(
        default_factory=tuple,
    )
    metadata: dict[str, JsonValue] = Field(
        default_factory=dict,
    )

    @model_validator(mode="after")
    def validate_role_stage(self) -> Self:
        allowed_stages = _ALLOWED_STAGES_BY_ROLE[self.role]

        if self.stage not in allowed_stages:
            raise ValueError(
                f"Agent role {self.role.value} cannot execute "
                f"workflow stage {self.stage.value}."
            )

        return self


class AgentResponse(DomainModel):
    response_id: UUID = Field(
        default_factory=uuid4,
    )
    request_id: UUID
    workflow_id: UUID
    role: AgentRole
    success: bool
    output_model: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )
    output: dict[str, JsonValue] | None = None
    duration_ms: int = Field(
        ge=0,
    )
    raw_output_artifact_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )
    error_code: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )
    error_message: str | None = Field(
        default=None,
        min_length=1,
        max_length=2_000,
    )
    metadata: dict[str, JsonValue] = Field(
        default_factory=dict,
    )

    @model_validator(mode="after")
    def validate_result(self) -> Self:
        if self.success:
            if self.output_model is None:
                raise ValueError(
                    "A successful agent response must include an output model."
                )

            if self.output is None:
                raise ValueError("A successful agent response must include output.")

            if self.error_code is not None or self.error_message is not None:
                raise ValueError(
                    "A successful agent response cannot include error details."
                )

        if not self.success:
            if self.output is not None:
                raise ValueError("A failed agent response cannot include output.")

            if self.error_code is None or self.error_message is None:
                raise ValueError(
                    "A failed agent response must include an error "
                    "code and error message."
                )

        return self
