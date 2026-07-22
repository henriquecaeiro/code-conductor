from abc import ABC, abstractmethod
from uuid import UUID

from code_conductor.domain.agents import AgentRequest, AgentResponse


class AgentProvider(ABC):
    """Contract implemented by every mechanism capable of running an agent."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the stable provider identifier."""
        raise NotImplementedError

    @abstractmethod
    async def execute(self, request: AgentRequest) -> AgentResponse:
        """Execute an agent request and return its normalized response."""
        raise NotImplementedError

    @abstractmethod
    async def healthcheck(self) -> bool:
        """Report whether the provider is currently available."""
        raise NotImplementedError

    @abstractmethod
    async def cancel(self, request_id: UUID) -> bool:
        """Request cancellation for an execution, returning whether it was known."""
        raise NotImplementedError
