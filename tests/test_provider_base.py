import asyncio
from uuid import UUID, uuid4

import pytest

from code_conductor.domain.agents import AgentRequest, AgentResponse
from code_conductor.domain.enums import AgentRole, ProviderName, WorkflowStage
from code_conductor.domain.providers import ProviderCapabilities, ProviderHealth
from code_conductor.providers.base import AgentProvider, ResumeNotSupportedError


class StubProvider(AgentProvider):
    @property
    def name(self) -> ProviderName:
        return ProviderName.MOCK

    async def execute(self, request: AgentRequest) -> AgentResponse:
        raise NotImplementedError

    async def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider=ProviderName.MOCK,
            installed=True,
            authenticated=True,
        )

    async def discover_capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities()

    async def cancel(self, request_id: UUID) -> bool:
        return False


def stub_request() -> AgentRequest:
    return AgentRequest(
        workflow_id=uuid4(),
        role=AgentRole.PRODUCT_OWNER,
        stage=WorkflowStage.PRODUCT_OWNER,
        instruction="Produce a specification for the stub provider contract.",
        expected_output_model="TaskSpecification",
    )


def test_provider_contract_exposes_required_operations() -> None:
    provider = StubProvider()

    assert provider.name is ProviderName.MOCK
    assert AgentProvider.__abstractmethods__ == frozenset(
        {
            "name",
            "execute",
            "health_check",
            "discover_capabilities",
            "cancel",
        }
    )


def test_provider_health_check_reports_availability() -> None:
    health = asyncio.run(StubProvider().health_check())

    assert health.installed is True
    assert health.authenticated is True
    assert health.usable is True


def test_resume_is_optional_for_providers() -> None:
    provider = StubProvider()

    with pytest.raises(ResumeNotSupportedError, match="cannot resume session"):
        asyncio.run(provider.resume("session-001", stub_request()))
