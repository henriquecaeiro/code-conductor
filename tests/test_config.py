from pathlib import Path

import pytest

from code_conductor.config import (
    ConfigurationError,
    default_config_directory,
    enabled_providers,
    load_config,
)
from code_conductor.domain.enums import AgentRole, ModelTier, ProviderName

CONFIG_DIRECTORY = default_config_directory()


def write_config(directory: Path, **files: str) -> Path:
    for name, content in files.items():
        (directory / f"{name}.yaml").write_text(content, encoding="utf-8")

    return directory


MINIMAL_PROVIDERS = """
providers:
  - name: mock
    enabled: true
    command: mock
    allowed_models: [mock-deterministic]
    default_model: mock-deterministic
"""

MINIMAL_MODELS = """
model_tiers:
  fast:
    candidates: [{provider: mock, model: mock-deterministic}]
  balanced:
    candidates: []
  reasoning:
    candidates: []
  premium:
    candidates: []
"""

MINIMAL_ROUTING = """
roles:
  product_owner: {default_tier: fast}
  investigator: {default_tier: balanced}
  implementer: {default_tier: balanced, read_only: false}
  reviewer: {default_tier: reasoning, distinct_from_implementer: true}
"""

MINIMAL_BUDGETS = """
per_run:
  maximum_provider_calls: 4
  maximum_premium_calls: 0
  maximum_retries_per_step: 1
"""


def minimal_config_directory(tmp_path: Path) -> Path:
    return write_config(
        tmp_path,
        providers=MINIMAL_PROVIDERS,
        models=MINIMAL_MODELS,
        routing=MINIMAL_ROUTING,
        budgets=MINIMAL_BUDGETS,
    )


def test_repository_configuration_is_valid() -> None:
    config = load_config(CONFIG_DIRECTORY, environment={})

    assert ProviderName.MOCK in enabled_providers(config)
    assert set(config.models.model_tiers) == set(ModelTier)
    assert set(config.routing.roles) == set(AgentRole)


def test_reviewer_is_routed_away_from_the_implementer() -> None:
    config = load_config(CONFIG_DIRECTORY, environment={})

    reviewer = config.routing.roles[AgentRole.REVIEWER]
    implementer = config.routing.roles[AgentRole.IMPLEMENTER]

    assert reviewer.distinct_from_implementer is True
    assert reviewer.read_only is True
    assert implementer.read_only is False


def test_only_the_implementer_may_write() -> None:
    config = load_config(CONFIG_DIRECTORY, environment={})

    writable_roles = {
        role for role, routing in config.routing.roles.items() if not routing.read_only
    }

    assert writable_roles == {AgentRole.IMPLEMENTER}


def test_every_default_model_is_inside_its_allowlist() -> None:
    config = load_config(CONFIG_DIRECTORY, environment={})

    for settings in config.providers.providers:
        if settings.default_model is None:
            continue

        assert settings.default_model in settings.allowed_models


def test_a_provider_without_a_confirmed_model_is_accepted(tmp_path: Path) -> None:
    # A CLI whose models have not been discovered yet must still load, with an
    # empty allowlist, so nothing has to be invented to make the config valid.
    directory = write_config(
        tmp_path,
        providers=MINIMAL_PROVIDERS
        + "  - name: cursor\n    command: cursor-agent\n    allowed_models: []\n",
        models=MINIMAL_MODELS,
        routing=MINIMAL_ROUTING,
        budgets=MINIMAL_BUDGETS,
    )

    config = load_config(directory, environment={})
    cursor = config.providers.get(ProviderName.CURSOR)

    assert cursor is not None
    assert cursor.allowed_models == ()
    assert cursor.default_model is None


def test_a_default_model_outside_the_allowlist_is_rejected(tmp_path: Path) -> None:
    directory = write_config(
        tmp_path,
        providers="""
providers:
  - name: mock
    command: mock
    allowed_models: [mock-deterministic]
    default_model: invented-model
""",
        models=MINIMAL_MODELS,
        routing=MINIMAL_ROUTING,
        budgets=MINIMAL_BUDGETS,
    )

    with pytest.raises(ConfigurationError, match="not in its allowed models"):
        load_config(directory, environment={})


def test_environment_overrides_provider_settings(tmp_path: Path) -> None:
    directory = minimal_config_directory(tmp_path)

    config = load_config(
        directory,
        environment={
            "CODE_CONDUCTOR_MOCK_ENABLED": "false",
            "CODE_CONDUCTOR_MOCK_COMMAND": "mock-cli",
            "CODE_CONDUCTOR_MOCK_TIMEOUT_SECONDS": "45",
        },
    )
    settings = config.providers.get(ProviderName.MOCK)

    assert settings is not None
    assert settings.enabled is False
    assert settings.command == "mock-cli"
    assert settings.timeout_seconds == 45
    assert enabled_providers(config) == ()


def test_environment_overrides_the_premium_budget(tmp_path: Path) -> None:
    directory = minimal_config_directory(tmp_path)

    config = load_config(
        directory,
        environment={"CODE_CONDUCTOR_MAX_PREMIUM_CALLS": "3"},
    )

    assert config.budgets.per_run.maximum_premium_calls == 3


def test_invalid_boolean_override_is_rejected(tmp_path: Path) -> None:
    directory = minimal_config_directory(tmp_path)

    with pytest.raises(ConfigurationError, match="must be a boolean"):
        load_config(
            directory,
            environment={"CODE_CONDUCTOR_MOCK_ENABLED": "maybe"},
        )


def test_missing_configuration_file_is_reported(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="Configuration file not found"):
        load_config(tmp_path, environment={})


def test_unknown_model_in_a_tier_is_rejected(tmp_path: Path) -> None:
    directory = write_config(
        tmp_path,
        providers=MINIMAL_PROVIDERS,
        models="""
model_tiers:
  fast:
    candidates: [{provider: mock, model: invented-model}]
  balanced: {candidates: []}
  reasoning: {candidates: []}
  premium: {candidates: []}
""",
        routing=MINIMAL_ROUTING,
        budgets=MINIMAL_BUDGETS,
    )

    with pytest.raises(ConfigurationError, match="is not allowed for provider"):
        load_config(directory, environment={})


def test_missing_role_routing_is_rejected(tmp_path: Path) -> None:
    directory = write_config(
        tmp_path,
        providers=MINIMAL_PROVIDERS,
        models=MINIMAL_MODELS,
        routing="roles:\n  product_owner: {default_tier: fast}\n",
        budgets=MINIMAL_BUDGETS,
    )

    with pytest.raises(ConfigurationError, match="Missing routing configuration"):
        load_config(directory, environment={})


def test_duplicated_provider_is_rejected(tmp_path: Path) -> None:
    directory = write_config(
        tmp_path,
        providers=MINIMAL_PROVIDERS + MINIMAL_PROVIDERS.replace("providers:", ""),
        models=MINIMAL_MODELS,
        routing=MINIMAL_ROUTING,
        budgets=MINIMAL_BUDGETS,
    )

    with pytest.raises(ConfigurationError, match="only once"):
        load_config(directory, environment={})
