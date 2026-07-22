from code_conductor.providers.base import AgentProvider
from code_conductor.providers.mock import MockAgentProvider, MockScenario


class UnknownProviderError(ValueError):
    """Raised when the requested provider has not been configured."""


def create_agent_provider(
    provider_name: str,
    *,
    scenario: MockScenario | str = MockScenario.SUCCESS,
    delay_seconds: float = 0,
) -> AgentProvider:
    """Create a provider by stable name without leaking implementation details."""
    if provider_name == "mock":
        return MockAgentProvider(scenario=scenario, delay_seconds=delay_seconds)

    raise UnknownProviderError(
        f"No agent provider is registered with name {provider_name!r}."
    )
