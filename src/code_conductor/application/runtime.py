from collections.abc import Mapping

from code_conductor.config.schema import CodeConductorConfig
from code_conductor.domain.enums import (
    AgentRole,
    ExecutionMode,
    ProviderName,
    ReasoningEffort,
    WorkflowStage,
)
from code_conductor.domain.providers import ProviderHealth
from code_conductor.domain.runtime import (
    CONFIGURABLE_STAGES,
    ExecutionConfiguration,
    RunStageProfile,
    RuntimeCatalog,
    RuntimeModelCapability,
    RuntimeProviderCatalog,
    StageExecutionProfile,
)
from code_conductor.routing.models import ModelRoutingRequest
from code_conductor.routing.router import ModelRouter, NoAvailableProviderError

CONFIGURABLE_PROVIDERS = frozenset({ProviderName.CODEX, ProviderName.CURSOR})

ROLE_FOR_STAGE: dict[WorkflowStage, AgentRole] = {
    WorkflowStage.PRODUCT_OWNER: AgentRole.PRODUCT_OWNER,
    WorkflowStage.INVESTIGATION: AgentRole.INVESTIGATOR,
    WorkflowStage.IMPLEMENTATION: AgentRole.IMPLEMENTER,
    WorkflowStage.REVIEW: AgentRole.REVIEWER,
    WorkflowStage.FINAL_SUMMARY: AgentRole.PRODUCT_OWNER,
}


class RuntimeConfigurationError(ValueError):
    """Raised before execution when a runtime selection cannot be honored."""


def build_runtime_catalog(
    config: CodeConductorConfig,
    health: Mapping[ProviderName, ProviderHealth],
) -> RuntimeCatalog:
    providers: list[RuntimeProviderCatalog] = []

    for settings in config.providers.providers:
        if settings.name not in CONFIGURABLE_PROVIDERS:
            continue

        provider_health = health.get(settings.name)
        available = (
            set(provider_health.available_models)
            if provider_health and provider_health.available_models
            else set(settings.allowed_models)
        )
        models: list[RuntimeModelCapability] = []
        for model in settings.allowed_models:
            capability = config.model_capabilities.get(settings.name, model)
            if capability is None or model not in available:
                continue
            models.append(
                RuntimeModelCapability(
                    id=model,
                    label=capability.label,
                    supported_efforts=capability.supported_efforts,
                    default_effort=capability.default_effort,
                )
            )

        providers.append(
            RuntimeProviderCatalog(
                provider=settings.name,
                enabled=settings.enabled,
                installed=provider_health.installed if provider_health else False,
                authenticated=(
                    provider_health.authenticated if provider_health else False
                ),
                models=tuple(models),
                limitations=provider_health.limitations if provider_health else (),
            )
        )

    recommended = _recommended_profiles(config, health)
    return RuntimeCatalog(
        providers=tuple(providers),
        recommended_profiles=recommended,
    )


def _recommended_profiles(
    config: CodeConductorConfig,
    health: Mapping[ProviderName, ProviderHealth],
) -> dict[WorkflowStage, StageExecutionProfile]:
    router = ModelRouter(config)
    profiles: dict[WorkflowStage, StageExecutionProfile] = {}
    implementer_provider: ProviderName | None = None

    for stage in CONFIGURABLE_STAGES:
        try:
            decision = router.route(
                ModelRoutingRequest(
                    agent_role=ROLE_FOR_STAGE[stage],
                    implementer_provider=(
                        implementer_provider if stage is WorkflowStage.REVIEW else None
                    ),
                ),
                health=health,
            )
        except NoAvailableProviderError:
            continue

        if decision.model is None:
            continue
        capability = config.model_capabilities.get(decision.provider, decision.model)
        effort = (
            capability.default_effort
            if capability is not None
            else ReasoningEffort.AUTOMATIC
        )
        profiles[stage] = StageExecutionProfile(
            provider=decision.provider,
            model=decision.model,
            reasoning_effort=effort,
        )
        if stage is WorkflowStage.IMPLEMENTATION:
            implementer_provider = decision.provider

    return profiles


def validate_execution_configuration(
    config: CodeConductorConfig,
    execution: ExecutionConfiguration,
    health: Mapping[ProviderName, ProviderHealth],
) -> tuple[RunStageProfile, ...]:
    if execution.mode is ExecutionMode.AUTOMATIC:
        return tuple(
            RunStageProfile(stage=stage, mode=ExecutionMode.AUTOMATIC)
            for stage in CONFIGURABLE_STAGES
        )

    profiles: list[RunStageProfile] = []
    for stage in CONFIGURABLE_STAGES:
        requested = execution.profile_for(stage)
        if requested is None:
            raise RuntimeConfigurationError(
                f"Missing custom runtime profile for {stage.value}."
            )
        settings = config.providers.get(requested.provider)
        provider_health = health.get(requested.provider)
        if (
            requested.provider not in CONFIGURABLE_PROVIDERS
            or settings is None
            or not settings.enabled
        ):
            raise RuntimeConfigurationError(
                f"Provider {requested.provider.value!r} is not enabled."
            )
        if provider_health is None or not provider_health.usable:
            raise RuntimeConfigurationError(
                f"Provider {requested.provider.value!r} is unavailable."
            )
        if requested.model not in settings.allowed_models:
            raise RuntimeConfigurationError(
                f"Model {requested.model!r} is not allowed for provider "
                f"{requested.provider.value!r}."
            )
        if (
            provider_health.available_models
            and requested.model not in provider_health.available_models
        ):
            raise RuntimeConfigurationError(
                f"Model {requested.model!r} is unavailable for provider "
                f"{requested.provider.value!r}."
            )
        capability = config.model_capabilities.get(requested.provider, requested.model)
        if capability is None:
            raise RuntimeConfigurationError(
                f"No confirmed capabilities exist for model {requested.model!r}."
            )
        if requested.reasoning_effort not in capability.supported_efforts:
            raise RuntimeConfigurationError(
                f"Effort {requested.reasoning_effort.value!r} is not supported "
                f"by {requested.provider.value}/{requested.model}."
            )
        effective_effort = (
            capability.default_effort
            if requested.reasoning_effort is ReasoningEffort.AUTOMATIC
            else requested.reasoning_effort
        )
        profiles.append(
            RunStageProfile(
                stage=stage,
                mode=ExecutionMode.CUSTOM,
                requested_provider=requested.provider,
                requested_model=requested.model,
                requested_effort=requested.reasoning_effort,
                effective_provider=requested.provider,
                effective_model=requested.model,
                effective_effort=effective_effort,
            )
        )

    return tuple(profiles)
