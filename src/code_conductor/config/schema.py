from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from code_conductor.domain.enums import (
    AgentRole,
    ModelTier,
    ProviderName,
    ReasoningEffort,
)


class ConfigModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
        protected_namespaces=(),
    )


class ProviderSettings(ConfigModel):
    name: ProviderName
    enabled: bool = True
    command: str = Field(
        min_length=1,
        max_length=500,
    )
    timeout_seconds: int = Field(
        default=300,
        ge=1,
        le=3_600,
    )
    allowed_models: tuple[str, ...] = Field(
        default_factory=tuple,
    )
    default_model: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )
    # Pinning the reasoning effort keeps a run reproducible. Without it the CLI
    # inherits whatever the user set globally, and an effort one model accepts
    # can be rejected outright by another.
    reasoning_effort: ReasoningEffort | None = None

    @model_validator(mode="after")
    def validate_default_model(self) -> Self:
        if self.default_model is not None and self.default_model not in (
            self.allowed_models
        ):
            raise ValueError(
                f"Provider {self.name.value!r} declares default model "
                f"{self.default_model!r}, which is not in its allowed models."
            )

        return self


class ProvidersConfig(ConfigModel):
    providers: tuple[ProviderSettings, ...] = Field(
        min_length=1,
    )

    @model_validator(mode="after")
    def validate_unique_providers(self) -> Self:
        names = [settings.name for settings in self.providers]

        if len(names) != len(set(names)):
            raise ValueError("Each provider may be configured only once.")

        return self

    def get(self, name: ProviderName) -> ProviderSettings | None:
        """Return the settings for a provider, when it is configured."""
        for settings in self.providers:
            if settings.name is name:
                return settings

        return None


class ModelCandidate(ConfigModel):
    provider: ProviderName
    model: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )


class TierSettings(ConfigModel):
    purpose: tuple[str, ...] = Field(
        default_factory=tuple,
    )
    candidates: tuple[ModelCandidate, ...] = Field(
        default_factory=tuple,
    )


class ModelsConfig(ConfigModel):
    model_tiers: dict[ModelTier, TierSettings]

    @model_validator(mode="after")
    def validate_every_tier_is_declared(self) -> Self:
        missing = sorted(
            tier.value for tier in ModelTier if tier not in self.model_tiers
        )

        if missing:
            raise ValueError(f"Missing model tier configuration: {', '.join(missing)}.")

        return self


class ModelCapabilitySettings(ConfigModel):
    label: str = Field(min_length=1, max_length=200)
    supported_efforts: tuple[ReasoningEffort, ...] = (ReasoningEffort.AUTOMATIC,)
    default_effort: ReasoningEffort = ReasoningEffort.AUTOMATIC

    @model_validator(mode="after")
    def validate_efforts(self) -> Self:
        if ReasoningEffort.AUTOMATIC not in self.supported_efforts:
            raise ValueError("Every model must support automatic effort.")
        if self.default_effort not in self.supported_efforts:
            raise ValueError("The default effort must be supported.")
        return self


class ProviderModelCapabilities(ConfigModel):
    models: dict[str, ModelCapabilitySettings] = Field(default_factory=dict)


class ModelCapabilitiesConfig(ConfigModel):
    providers: dict[ProviderName, ProviderModelCapabilities] = Field(
        default_factory=dict
    )

    def get(self, provider: ProviderName, model: str) -> ModelCapabilitySettings | None:
        """Return explicitly confirmed capabilities for a provider model."""
        provider_settings = self.providers.get(provider)
        return (
            None if provider_settings is None else provider_settings.models.get(model)
        )


class RoleRouting(ConfigModel):
    default_tier: ModelTier
    escalation_tier: ModelTier | None = None
    read_only: bool = True
    distinct_from_implementer: bool = False
    fallback: tuple[ModelCandidate, ...] = Field(
        default_factory=tuple,
    )


class RoutingConfig(ConfigModel):
    roles: dict[AgentRole, RoleRouting]

    @model_validator(mode="after")
    def validate_every_role_is_declared(self) -> Self:
        missing = sorted(role.value for role in AgentRole if role not in self.roles)

        if missing:
            raise ValueError(f"Missing routing configuration: {', '.join(missing)}.")

        return self


class PerRunBudget(ConfigModel):
    maximum_provider_calls: int = Field(
        default=12,
        ge=1,
    )
    maximum_premium_calls: int = Field(
        default=1,
        ge=0,
    )
    maximum_retries_per_step: int = Field(
        default=1,
        ge=0,
    )


class ProviderBudget(ConfigModel):
    reserve_for: tuple[str, ...] = Field(
        default_factory=tuple,
    )
    default_for: tuple[str, ...] = Field(
        default_factory=tuple,
    )


class BudgetsConfig(ConfigModel):
    per_run: PerRunBudget = Field(
        default_factory=PerRunBudget,
    )
    providers: dict[ProviderName, ProviderBudget] = Field(
        default_factory=dict,
    )


class CodeConductorConfig(ConfigModel):
    providers: ProvidersConfig
    models: ModelsConfig
    model_capabilities: ModelCapabilitiesConfig = Field(
        default_factory=ModelCapabilitiesConfig
    )
    routing: RoutingConfig
    budgets: BudgetsConfig

    @model_validator(mode="after")
    def validate_models_are_allowed(self) -> Self:
        for tier, settings in self.models.model_tiers.items():
            for candidate in settings.candidates:
                self._validate_candidate(candidate, context=f"tier {tier.value!r}")

        for role, routing in self.routing.roles.items():
            for candidate in routing.fallback:
                self._validate_candidate(
                    candidate,
                    context=f"fallback for role {role.value!r}",
                )

        for provider, capabilities in self.model_capabilities.providers.items():
            provider_settings = self.providers.get(provider)
            if provider_settings is None:
                raise ValueError(
                    f"Capabilities declared for unknown provider {provider.value!r}."
                )
            unknown = sorted(
                set(capabilities.models) - set(provider_settings.allowed_models)
            )
            if unknown:
                raise ValueError(
                    f"Capabilities for provider {provider.value!r} contain models "
                    f"outside the allowlist: {', '.join(unknown)}."
                )

        return self

    def _validate_candidate(self, candidate: ModelCandidate, *, context: str) -> None:
        settings = self.providers.get(candidate.provider)

        if settings is None:
            raise ValueError(
                f"Unknown provider {candidate.provider.value!r} in {context}."
            )

        if candidate.model is None:
            return

        if candidate.model not in settings.allowed_models:
            raise ValueError(
                f"Model {candidate.model!r} in {context} is not allowed for "
                f"provider {candidate.provider.value!r}."
            )
