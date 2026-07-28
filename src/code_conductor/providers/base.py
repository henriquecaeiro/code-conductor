from abc import ABC, abstractmethod
from uuid import UUID

from code_conductor.domain.agents import AgentRequest, AgentResponse
from code_conductor.domain.enums import ProviderName
from code_conductor.domain.providers import ProviderCapabilities, ProviderHealth


class ResumeNotSupportedError(NotImplementedError):
    """Raised when a provider cannot continue a previously created session."""


class AgentProvider(ABC):
    """Contract implemented by every mechanism capable of running an agent."""

    @property
    @abstractmethod
    def name(self) -> ProviderName:
        """Return the stable provider identifier."""
        raise NotImplementedError

    @abstractmethod
    async def execute(self, request: AgentRequest) -> AgentResponse:
        """Execute an agent request and return its normalized response."""
        raise NotImplementedError

    @abstractmethod
    async def health_check(self) -> ProviderHealth:
        """Report installation, authentication and capability state."""
        raise NotImplementedError

    @abstractmethod
    async def discover_capabilities(self) -> ProviderCapabilities:
        """Report the execution features this installation actually supports."""
        raise NotImplementedError

    @abstractmethod
    async def cancel(self, request_id: UUID) -> bool:
        """Request cancellation for an execution, returning whether it was known."""
        raise NotImplementedError

    async def resume(
        self,
        session_id: str,
        request: AgentRequest,
    ) -> AgentResponse:
        """Continue a provider session, when the installation supports it."""
        raise ResumeNotSupportedError(
            f"Provider {self.name.value!r} cannot resume session {session_id!r}."
        )
