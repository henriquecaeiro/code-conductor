from code_conductor.config.loader import load_config
from code_conductor.config.schema import CodeConductorConfig, ProviderSettings
from code_conductor.domain.enums import ProviderName
from code_conductor.providers.base import AgentProvider
from code_conductor.providers.claude import ClaudeCodeCliProvider
from code_conductor.providers.cli import CliAgentProvider
from code_conductor.providers.codex import CodexCliProvider
from code_conductor.providers.cursor import CursorCliProvider
from code_conductor.providers.mock import MockAgentProvider, MockScenario

CLI_PROVIDERS: dict[ProviderName, type[CliAgentProvider]] = {
    ProviderName.CODEX: CodexCliProvider,
    ProviderName.CLAUDE: ClaudeCodeCliProvider,
    ProviderName.CURSOR: CursorCliProvider,
}


class UnknownProviderError(ValueError):
    """Raised when the requested provider has not been configured."""


class ProviderDisabledError(ValueError):
    """Raised when the requested provider is configured but switched off."""


def _resolve_name(provider_name: str | ProviderName) -> ProviderName:
    try:
        return ProviderName(provider_name)
    except ValueError as error:
        raise UnknownProviderError(
            f"Agent provider not registered with name {str(provider_name)!r}."
        ) from error


def create_cli_provider(settings: ProviderSettings) -> CliAgentProvider:
    """Create a CLI-backed provider directly from its settings."""
    provider_class = CLI_PROVIDERS.get(settings.name)

    if provider_class is None:
        raise UnknownProviderError(
            f"Agent provider not registered with name {settings.name.value!r}."
        )

    return provider_class(settings)


def create_agent_provider(
    provider_name: str | ProviderName,
    *,
    config: CodeConductorConfig | None = None,
    scenario: MockScenario | str = MockScenario.SUCCESS,
    delay_seconds: float = 0,
    require_enabled: bool = False,
) -> AgentProvider:
    """Create a provider by stable name without leaking implementation details."""
    name = _resolve_name(provider_name)

    if name is ProviderName.MOCK:
        return MockAgentProvider(scenario=scenario, delay_seconds=delay_seconds)

    active_config = config if config is not None else load_config()
    settings = active_config.providers.get(name)

    if settings is None:
        raise UnknownProviderError(
            f"Agent provider not registered with name {name.value!r}."
        )

    if require_enabled and not settings.enabled:
        raise ProviderDisabledError(
            f"Agent provider {name.value!r} is disabled in the configuration."
        )

    return create_cli_provider(settings)
