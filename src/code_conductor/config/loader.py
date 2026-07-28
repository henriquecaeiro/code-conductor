import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from code_conductor.config.schema import (
    BudgetsConfig,
    CodeConductorConfig,
    ModelCapabilitiesConfig,
    ModelsConfig,
    ProvidersConfig,
    ProviderSettings,
    RoutingConfig,
)
from code_conductor.domain.enums import ProviderName

ENV_PREFIX = "CODE_CONDUCTOR"

_TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
_FALSE_VALUES = frozenset({"0", "false", "no", "off"})


class ConfigurationError(ValueError):
    """Raised when configuration files are missing, unreadable or invalid."""


def default_config_directory() -> Path:
    """Return the configuration directory, honouring the environment override."""
    override = os.environ.get(f"{ENV_PREFIX}_CONFIG_DIR")

    if override:
        return Path(override)

    return Path(__file__).resolve().parents[3] / "config"


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ConfigurationError(f"Configuration file not found: {path}")

    try:
        content = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise ConfigurationError(
            f"Configuration file {path} is not valid YAML: {error}"
        ) from error

    if content is None:
        return {}

    if not isinstance(content, dict):
        raise ConfigurationError(
            f"Configuration file {path} must contain a mapping at the top level."
        )

    return content


def _parse_bool(value: str, *, variable: str) -> bool:
    normalized = value.strip().lower()

    if normalized in _TRUE_VALUES:
        return True

    if normalized in _FALSE_VALUES:
        return False

    raise ConfigurationError(
        f"Environment variable {variable} must be a boolean, received {value!r}."
    )


def _parse_int(value: str, *, variable: str) -> int:
    try:
        return int(value.strip())
    except ValueError:
        raise ConfigurationError(
            f"Environment variable {variable} must be an integer, received {value!r}."
        ) from None


def _apply_provider_overrides(
    providers: ProvidersConfig,
    environment: Mapping[str, str],
) -> ProvidersConfig:
    overridden: list[ProviderSettings] = []

    for settings in providers.providers:
        updates: dict[str, Any] = {}
        upper = settings.name.value.upper()

        enabled_variable = f"{ENV_PREFIX}_{upper}_ENABLED"
        if enabled_variable in environment:
            updates["enabled"] = _parse_bool(
                environment[enabled_variable],
                variable=enabled_variable,
            )

        command_variable = f"{ENV_PREFIX}_{upper}_COMMAND"
        if environment.get(command_variable):
            updates["command"] = environment[command_variable]

        timeout_variable = f"{ENV_PREFIX}_{upper}_TIMEOUT_SECONDS"
        if timeout_variable in environment:
            updates["timeout_seconds"] = _parse_int(
                environment[timeout_variable],
                variable=timeout_variable,
            )

        overridden.append(
            settings.model_copy(update=updates) if updates else settings,
        )

    return ProvidersConfig(providers=tuple(overridden))


def _apply_budget_overrides(
    budgets: BudgetsConfig,
    environment: Mapping[str, str],
) -> BudgetsConfig:
    variable = f"{ENV_PREFIX}_MAX_PREMIUM_CALLS"

    if variable not in environment:
        return budgets

    per_run = budgets.per_run.model_copy(
        update={
            "maximum_premium_calls": _parse_int(
                environment[variable],
                variable=variable,
            )
        }
    )

    return budgets.model_copy(update={"per_run": per_run})


def load_config(
    config_directory: Path | None = None,
    *,
    environment: Mapping[str, str] | None = None,
) -> CodeConductorConfig:
    """Load and validate every configuration file, applying env overrides."""
    directory = config_directory or default_config_directory()
    env = environment if environment is not None else os.environ

    try:
        providers = ProvidersConfig.model_validate(
            _read_yaml(directory / "providers.yaml")
        )
        models = ModelsConfig.model_validate(_read_yaml(directory / "models.yaml"))
        capabilities_path = directory / "model_capabilities.yaml"
        model_capabilities = (
            ModelCapabilitiesConfig.model_validate(_read_yaml(capabilities_path))
            if capabilities_path.is_file()
            else ModelCapabilitiesConfig()
        )
        routing = RoutingConfig.model_validate(_read_yaml(directory / "routing.yaml"))
        budgets = BudgetsConfig.model_validate(_read_yaml(directory / "budgets.yaml"))
    except ValidationError as error:
        raise ConfigurationError(f"Invalid configuration: {error}") from error

    try:
        return CodeConductorConfig(
            providers=_apply_provider_overrides(providers, env),
            models=models,
            model_capabilities=model_capabilities,
            routing=routing,
            budgets=_apply_budget_overrides(budgets, env),
        )
    except ValidationError as error:
        raise ConfigurationError(f"Invalid configuration: {error}") from error


def enabled_providers(config: CodeConductorConfig) -> tuple[ProviderName, ...]:
    """List the providers the operator has enabled, in configuration order."""
    return tuple(
        settings.name for settings in config.providers.providers if settings.enabled
    )
