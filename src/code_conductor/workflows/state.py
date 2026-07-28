from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import NotRequired, TypedDict
from uuid import UUID

from code_conductor.domain import (
    AgentRole,
    FinalSummary,
    ImplementationReport,
    InvestigationReport,
    ReviewReport,
    TaskSpecification,
)
from code_conductor.providers import AgentProvider


@dataclass(frozen=True, slots=True)
class LinearWorkflowContext:
    """The providers a run may use, one per agent role.

    A single provider still works for offline and development runs. Assigning
    different providers per role is what keeps review independent from
    implementation.
    """

    provider: AgentProvider
    providers: Mapping[AgentRole, AgentProvider] = field(default_factory=dict)

    def provider_for(self, role: AgentRole) -> AgentProvider:
        """Return the provider assigned to a role, falling back to the default."""
        return self.providers.get(role, self.provider)

    def is_independent_review(self) -> bool:
        """Report whether review runs on a different provider than implementation."""
        implementer = self.provider_for(AgentRole.IMPLEMENTER)
        reviewer = self.provider_for(AgentRole.REVIEWER)

        return implementer.name is not reviewer.name


class LinearWorkflowState(TypedDict):
    workflow_id: UUID
    user_request: str
    attempt: int
    executed_nodes: tuple[str, ...]
    task_specification: NotRequired[TaskSpecification]
    investigation_report: NotRequired[InvestigationReport]
    implementation_report: NotRequired[ImplementationReport]
    review_report: NotRequired[ReviewReport]
    final_summary: NotRequired[FinalSummary]


class LinearWorkflowUpdate(TypedDict, total=False):
    executed_nodes: tuple[str, ...]
    task_specification: TaskSpecification
    investigation_report: InvestigationReport
    implementation_report: ImplementationReport
    review_report: ReviewReport
    final_summary: FinalSummary
