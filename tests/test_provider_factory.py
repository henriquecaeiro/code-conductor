import asyncio

import pytest

from code_conductor.providers import AgentProvider
from code_conductor.providers.factory import (
    UnknownProviderError,
    create_agent_provider,
)


def test_factory_creates_mock_provider() -> None:
    provider = create_agent_provider("mock")

    assert isinstance(provider, AgentProvider)
    assert provider.name == "mock"
    assert asyncio.run(provider.health_check()).usable is True


def test_factory_rejects_unknown_provider() -> None:
    with pytest.raises(UnknownProviderError, match="not registered"):
        create_agent_provider("unregistered_provider")
