from pathlib import Path

import pytest
from pydantic import ValidationError

from code_conductor.application.runtime import (
    RuntimeConfigurationError,
    build_runtime_catalog,
    validate_execution_configuration,
)
from code_conductor.config import default_config_directory, load_config
from code_conductor.domain.enums import (
    ExecutionMode,
    ProviderName,
    ReasoningEffort,
    WorkflowStage,
)
from code_conductor.domain.providers import ProviderHealth
from code_conductor.domain.runtime import (
    ExecutionConfiguration,
    StageExecutionProfile,
)
from code_conductor.domain.state import WorkflowState
from code_conductor.persistence.uow import Database

CONFIG = load_config(default_config_directory(), environment={})


def health() -> dict[ProviderName, ProviderHealth]:
    return {
        ProviderName.CODEX: ProviderHealth(
            provider=ProviderName.CODEX,
            installed=True,
            authenticated=True,
            available_models=("gpt-5.5", "gpt-5.6-terra"),
        ),
        ProviderName.CURSOR: ProviderHealth(
            provider=ProviderName.CURSOR,
            installed=True,
            authenticated=True,
            available_models=("composer-2.5", "gpt-5.6-sol-high"),
        ),
    }


def custom_configuration(
    *,
    investigation_effort: ReasoningEffort = ReasoningEffort.MEDIUM,
) -> ExecutionConfiguration:
    return ExecutionConfiguration(
        mode=ExecutionMode.CUSTOM,
        stage_profiles={
            WorkflowStage.PRODUCT_OWNER: StageExecutionProfile(
                provider=ProviderName.CURSOR,
                model="composer-2.5",
            ),
            WorkflowStage.INVESTIGATION: StageExecutionProfile(
                provider=ProviderName.CODEX,
                model="gpt-5.5",
                reasoning_effort=investigation_effort,
            ),
            WorkflowStage.IMPLEMENTATION: StageExecutionProfile(
                provider=ProviderName.CODEX,
                model="gpt-5.5",
                reasoning_effort=ReasoningEffort.MEDIUM,
            ),
            WorkflowStage.REVIEW: StageExecutionProfile(
                provider=ProviderName.CURSOR,
                model="gpt-5.6-sol-high",
            ),
        },
    )


def test_automatic_configuration_requires_no_profiles() -> None:
    profiles = validate_execution_configuration(
        CONFIG,
        ExecutionConfiguration(),
        {},
    )

    assert len(profiles) == 5
    assert all(profile.mode is ExecutionMode.AUTOMATIC for profile in profiles)


def test_custom_configuration_is_exact_and_final_summary_inherits() -> None:
    profiles = validate_execution_configuration(
        CONFIG,
        custom_configuration(),
        health(),
    )
    by_stage = {profile.stage: profile for profile in profiles}

    assert by_stage[WorkflowStage.IMPLEMENTATION].effective_model == "gpt-5.5"
    assert (
        by_stage[WorkflowStage.FINAL_SUMMARY].effective_provider is ProviderName.CURSOR
    )
    assert by_stage[WorkflowStage.FINAL_SUMMARY].effective_model == "composer-2.5"


def test_unsupported_effort_is_rejected() -> None:
    with pytest.raises(RuntimeConfigurationError, match="not supported"):
        validate_execution_configuration(
            CONFIG,
            custom_configuration(investigation_effort=ReasoningEffort.HIGH),
            health(),
        )


def test_reviewer_must_differ_from_implementer() -> None:
    payload = custom_configuration().model_dump()
    payload["stage_profiles"]["review"] = {
        "provider": "codex",
        "model": "gpt-5.5",
        "reasoning_effort": "medium",
    }

    with pytest.raises(ValidationError, match="different provider"):
        ExecutionConfiguration.model_validate(payload)


def test_shell_characters_cannot_enter_the_model_allowlist() -> None:
    payload = custom_configuration().model_dump()
    payload["stage_profiles"]["investigation"]["model"] = "gpt-5.5; rm -rf /"
    execution = ExecutionConfiguration.model_validate(payload)

    with pytest.raises(RuntimeConfigurationError, match="not allowed"):
        validate_execution_configuration(CONFIG, execution, health())


def test_catalog_exposes_only_confirmed_available_models() -> None:
    catalog = build_runtime_catalog(CONFIG, health())
    codex = next(
        provider
        for provider in catalog.providers
        if provider.provider is ProviderName.CODEX
    )

    assert {model.id for model in codex.models} == {"gpt-5.5", "gpt-5.6-terra"}
    terra = next(model for model in codex.models if model.id == "gpt-5.6-terra")
    assert ReasoningEffort.MAX in terra.supported_efforts


@pytest.mark.asyncio
async def test_profiles_survive_database_restart(tmp_path: Path) -> None:
    url = f"sqlite+aiosqlite:///{(tmp_path / 'runtime.db').as_posix()}"
    database = Database(url)
    await database.create_schema()
    state = WorkflowState()
    profiles = validate_execution_configuration(
        CONFIG, custom_configuration(), health()
    )

    async with database.unit_of_work() as uow:
        await uow.repositories.workflows.create(
            state,
            user_request="Persist this custom runtime configuration.",
        )
        await uow.repositories.execution_profiles.replace(state.workflow_id, profiles)
    await database.dispose()

    reopened = Database(url)
    async with reopened.unit_of_work() as uow:
        stored = await uow.repositories.execution_profiles.list_for(state.workflow_id)
    await reopened.dispose()

    assert stored == profiles
