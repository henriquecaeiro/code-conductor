from uuid import UUID

from code_conductor.domain.agents import AgentRequest, AgentResponse
from code_conductor.providers.base import AgentProvider


class StubProvider(AgentProvider):
    @property
    def name(self) -> str:
        return "stub"

    async def execute(self, request: AgentRequest) -> AgentResponse:
        raise NotImplementedError

    async def healthcheck(self) -> bool:
        return True

    async def cancel(self, request_id: UUID) -> bool:
        return False


def test_provider_contract_exposes_required_operations() -> None:
    provider = StubProvider()

    assert provider.name == "stub"
    assert AgentProvider.__abstractmethods__ == frozenset(
        {"name", "execute", "healthcheck", "cancel"}
    )
