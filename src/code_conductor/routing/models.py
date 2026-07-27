from enum import StrEnum, unique

from pydantic import Field

from code_conductor.domain.base import DomainModel
from code_conductor.domain.enums import (
    AgentRole,
    ErrorCode,
    ModelTier,
    ProviderName,
)


@unique
class Complexity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@unique
class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


TIER_ORDER: tuple[ModelTier, ...] = (
    ModelTier.FAST,
    ModelTier.BALANCED,
    ModelTier.REASONING,
    ModelTier.PREMIUM,
)


class RoutedModel(DomainModel):
    provider: ProviderName
    model: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )
    tier: ModelTier


class ModelRoutingRequest(DomainModel):
    agent_role: AgentRole
    task_type: str = Field(
        default="general",
        min_length=1,
        max_length=100,
    )
    complexity: Complexity = Complexity.MEDIUM
    risk: RiskLevel = RiskLevel.LOW
    context_size: int = Field(
        default=0,
        ge=0,
    )
    requires_edit: bool = False
    requires_tools: bool = False
    preferred_provider: ProviderName | None = None
    excluded_providers: tuple[ProviderName, ...] = Field(
        default_factory=tuple,
    )
    previous_failures: tuple[ErrorCode, ...] = Field(
        default_factory=tuple,
    )
    # Set for the Reviewer so it never runs on the provider that implemented.
    implementer_provider: ProviderName | None = None
    premium_authorized: bool = False


class ModelRoutingDecision(DomainModel):
    provider: ProviderName
    model: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )
    tier: ModelTier
    reason: str = Field(
        min_length=1,
        max_length=500,
    )
    fallback_chain: tuple[RoutedModel, ...] = Field(
        default_factory=tuple,
    )
    escalation_required: bool = False
