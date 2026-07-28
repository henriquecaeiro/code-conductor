from datetime import UTC, datetime
from typing import Self
from uuid import UUID

from pydantic import Field, JsonValue, field_validator, model_validator

from code_conductor.domain.base import DomainModel
from code_conductor.domain.enums import (
    AgentRole,
    ErrorCode,
    ExecutionMode,
    ModelTier,
    ProviderName,
    ProviderSessionStatus,
    ReasoningEffort,
)


def utc_now() -> datetime:
    return datetime.now(UTC)


RETRYABLE_ERROR_CODES: frozenset[ErrorCode] = frozenset(
    {
        ErrorCode.PROVIDER_UNAVAILABLE,
        ErrorCode.PROCESS_TIMEOUT,
        ErrorCode.MODEL_RESPONSE_INVALID,
    }
)

FALLBACK_ELIGIBLE_ERROR_CODES: frozenset[ErrorCode] = frozenset(
    {
        ErrorCode.PROVIDER_NOT_INSTALLED,
        ErrorCode.PROVIDER_NOT_AUTHENTICATED,
        ErrorCode.PROVIDER_UNAVAILABLE,
        ErrorCode.PROVIDER_USAGE_LIMIT,
        ErrorCode.MODEL_NOT_AVAILABLE,
        ErrorCode.MODEL_RESPONSE_INVALID,
        ErrorCode.PROCESS_TIMEOUT,
        ErrorCode.PROCESS_EXIT_NON_ZERO,
    }
)


def is_retryable(code: ErrorCode) -> bool:
    """Report whether the same provider and model may be attempted again."""
    return code in RETRYABLE_ERROR_CODES


def is_fallback_eligible(code: ErrorCode) -> bool:
    """Report whether a different provider or model may be attempted."""
    return code in FALLBACK_ELIGIBLE_ERROR_CODES


class ProviderUsage(DomainModel):
    provider: ProviderName
    model: str = Field(
        min_length=1,
        max_length=200,
    )
    duration_ms: int = Field(
        ge=0,
    )
    turns: int = Field(
        default=0,
        ge=0,
    )
    input_tokens: int | None = Field(
        default=None,
        ge=0,
    )
    output_tokens: int | None = Field(
        default=None,
        ge=0,
    )
    cached_input_tokens: int | None = Field(
        default=None,
        ge=0,
    )
    reasoning_output_tokens: int | None = Field(
        default=None,
        ge=0,
    )
    cost_usd: float | None = Field(
        default=None,
        ge=0,
    )
    estimated: bool = False
    execution_mode: ExecutionMode = ExecutionMode.AUTOMATIC
    requested_effort: ReasoningEffort = ReasoningEffort.AUTOMATIC
    effective_effort: ReasoningEffort = ReasoningEffort.AUTOMATIC


class ProviderSession(DomainModel):
    session_id: str = Field(
        min_length=1,
        max_length=200,
    )
    provider: ProviderName
    model: str = Field(
        min_length=1,
        max_length=200,
    )
    agent_role: AgentRole
    workflow_id: UUID
    status: ProviderSessionStatus = ProviderSessionStatus.ACTIVE
    created_at: datetime = Field(
        default_factory=utc_now,
    )
    last_used_at: datetime = Field(
        default_factory=utc_now,
    )
    metadata: dict[str, JsonValue] = Field(
        default_factory=dict,
    )

    @field_validator("created_at", "last_used_at")
    @classmethod
    def validate_timestamps(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Provider session timestamps must include a timezone.")

        return value

    @model_validator(mode="after")
    def validate_session_order(self) -> Self:
        if self.last_used_at < self.created_at:
            raise ValueError("A provider session cannot be used before it was created.")

        return self


class ProviderCapabilities(DomainModel):
    supports_model_selection: bool = False
    supports_json_output: bool = False
    supports_stream_json_output: bool = False
    supports_resume: bool = False
    supports_output_schema: bool = False
    supports_read_only_mode: bool = False
    supports_working_directory: bool = False
    supports_cancellation: bool = False


class ProviderHealth(DomainModel):
    provider: ProviderName
    installed: bool
    authenticated: bool
    version: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )
    executable: str | None = Field(
        default=None,
        min_length=1,
        max_length=1_000,
    )
    capabilities: ProviderCapabilities = Field(
        default_factory=ProviderCapabilities,
    )
    available_models: tuple[str, ...] = Field(
        default_factory=tuple,
    )
    limitations: tuple[str, ...] = Field(
        default_factory=tuple,
    )
    checked_at: datetime = Field(
        default_factory=utc_now,
    )

    @field_validator("checked_at")
    @classmethod
    def validate_checked_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Provider health timestamps must include a timezone.")

        return value

    @model_validator(mode="after")
    def validate_health_consistency(self) -> Self:
        if self.authenticated and not self.installed:
            raise ValueError(
                "A provider that is not installed cannot be authenticated."
            )

        if not self.installed and self.available_models:
            raise ValueError(
                "A provider that is not installed cannot expose available models."
            )

        return self

    @property
    def usable(self) -> bool:
        """Report whether the provider can currently execute an agent request."""
        return self.installed and self.authenticated


class ProviderErrorDetail(DomainModel):
    code: ErrorCode
    message: str = Field(
        min_length=1,
        max_length=2_000,
    )
    provider: ProviderName
    model: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )
    tier: ModelTier | None = None
    attempt: int = Field(
        default=1,
        ge=1,
    )
    exit_code: int | None = None
    duration_ms: int = Field(
        default=0,
        ge=0,
    )
    stdout: str = Field(
        default="",
        max_length=20_000,
    )
    stderr: str = Field(
        default="",
        max_length=20_000,
    )
    details: dict[str, JsonValue] = Field(
        default_factory=dict,
    )

    @property
    def retryable(self) -> bool:
        """Report whether the same provider and model may be attempted again."""
        return is_retryable(self.code)

    @property
    def fallback_eligible(self) -> bool:
        """Report whether a different provider or model may be attempted."""
        return is_fallback_eligible(self.code)
