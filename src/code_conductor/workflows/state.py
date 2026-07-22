from dataclasses import dataclass
from typing import NotRequired, TypedDict
from uuid import UUID

from code_conductor.domain import (
    InvestigationReport,
    TaskSpecification,
)
from code_conductor.providers import AgentProvider


@dataclass(frozen=True, slots=True)
class LinearWorkflowContext:
    provider: AgentProvider


class LinearWorkflowState(TypedDict):
    workflow_id: UUID
    user_request: str
    executed_nodes: tuple[str, ...]
    task_specification: NotRequired[TaskSpecification]
    investigation_report: NotRequired[InvestigationReport]


class LinearWorkflowUpdate(TypedDict, total=False):
    executed_nodes: tuple[str, ...]
    task_specification: TaskSpecification
    investigation_report: InvestigationReport
