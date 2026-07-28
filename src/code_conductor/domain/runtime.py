from typing import Self

from pydantic import Field, model_validator

from code_conductor.domain.base import DomainModel
from code_conductor.domain.enums import (
    ExecutionMode,
    ProviderName,
    ReasoningEffort,
    WorkflowStage,
)

CONFIGURABLE_STAGES: tuple[WorkflowStage, ...] = tuple(WorkflowStage)


class StageExecutionProfile(DomainModel):
    provider: ProviderName
    model: str = Field(min_length=1, max_length=200)
    reasoning_effort: ReasoningEffort = ReasoningEffort.AUTOMATIC


class ExecutionConfiguration(DomainModel):
    mode: ExecutionMode = ExecutionMode.AUTOMATIC
    stage_profiles: dict[WorkflowStage, StageExecutionProfile] = Field(
        default_factory=dict
    )

    @model_validator(mode="after")
    def validate_mode(self) -> Self:
        if self.mode is ExecutionMode.AUTOMATIC and self.stage_profiles:
            raise ValueError("Automatic execution cannot declare stage profiles.")

        if self.mode is ExecutionMode.CUSTOM:
            required = set(CONFIGURABLE_STAGES) - {WorkflowStage.FINAL_SUMMARY}
            missing = sorted(
                stage.value for stage in required - self.stage_profiles.keys()
            )
            if missing:
                raise ValueError(
                    "Custom execution requires profiles for: "
                    + ", ".join(missing)
                    + "."
                )

            implementation = self.stage_profiles[WorkflowStage.IMPLEMENTATION]
            review = self.stage_profiles[WorkflowStage.REVIEW]
            if implementation.provider is review.provider:
                raise ValueError(
                    "The Reviewer must use a different provider from the Implementer."
                )

        return self

    def profile_for(self, stage: WorkflowStage) -> StageExecutionProfile | None:
        """Resolve the explicit profile, including final-summary inheritance."""
        profile = self.stage_profiles.get(stage)
        if profile is not None:
            return profile

        if self.mode is ExecutionMode.CUSTOM and stage is WorkflowStage.FINAL_SUMMARY:
            return self.stage_profiles.get(WorkflowStage.PRODUCT_OWNER)

        return None


class RunStageProfile(DomainModel):
    stage: WorkflowStage
    mode: ExecutionMode
    requested_provider: ProviderName | None = None
    requested_model: str | None = Field(default=None, min_length=1, max_length=200)
    requested_effort: ReasoningEffort = ReasoningEffort.AUTOMATIC
    effective_provider: ProviderName | None = None
    effective_model: str | None = Field(default=None, min_length=1, max_length=200)
    effective_effort: ReasoningEffort = ReasoningEffort.AUTOMATIC


class RuntimeModelCapability(DomainModel):
    id: str = Field(min_length=1, max_length=200)
    label: str = Field(min_length=1, max_length=200)
    supported_efforts: tuple[ReasoningEffort, ...] = (ReasoningEffort.AUTOMATIC,)
    default_effort: ReasoningEffort = ReasoningEffort.AUTOMATIC

    @model_validator(mode="after")
    def validate_default_effort(self) -> Self:
        if self.default_effort not in self.supported_efforts:
            raise ValueError("The default effort must be supported by the model.")
        if ReasoningEffort.AUTOMATIC not in self.supported_efforts:
            raise ValueError("Every model must support automatic effort.")
        return self


class RuntimeProviderCatalog(DomainModel):
    provider: ProviderName
    enabled: bool
    installed: bool
    authenticated: bool
    models: tuple[RuntimeModelCapability, ...] = ()
    limitations: tuple[str, ...] = ()


class RuntimeCatalog(DomainModel):
    providers: tuple[RuntimeProviderCatalog, ...]
    recommended_profiles: dict[WorkflowStage, StageExecutionProfile] = Field(
        default_factory=dict
    )
