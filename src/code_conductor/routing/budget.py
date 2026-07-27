from collections import Counter

from pydantic import Field

from code_conductor.config.schema import PerRunBudget
from code_conductor.domain.base import DomainModel
from code_conductor.domain.enums import ModelTier, ProviderName
from code_conductor.domain.providers import ProviderUsage


class BudgetSnapshot(DomainModel):
    provider_calls: int = Field(
        default=0,
        ge=0,
    )
    premium_calls: int = Field(
        default=0,
        ge=0,
    )
    failures: int = Field(
        default=0,
        ge=0,
    )
    escalations: int = Field(
        default=0,
        ge=0,
    )
    calls_by_provider: dict[ProviderName, int] = Field(
        default_factory=dict,
    )
    calls_by_model: dict[str, int] = Field(
        default_factory=dict,
    )
    retries_by_step: dict[str, int] = Field(
        default_factory=dict,
    )
    total_duration_ms: int = Field(
        default=0,
        ge=0,
    )
    total_input_tokens: int = Field(
        default=0,
        ge=0,
    )
    total_output_tokens: int = Field(
        default=0,
        ge=0,
    )
    total_cost_usd: float = Field(
        default=0,
        ge=0,
    )

    @property
    def remaining_calls_are_unknown(self) -> bool:
        """Report that no provider exposes a reliable monetary balance."""
        return True


class BudgetExceededError(RuntimeError):
    """Raised when a run would go past a configured consumption limit."""


class PremiumApprovalRequiredError(RuntimeError):
    """Raised when a premium model is needed but not yet authorized."""


class BudgetLedger:
    """Tracks what a single run consumed and enforces its configured limits."""

    def __init__(self, budget: PerRunBudget) -> None:
        self._budget = budget
        self._provider_calls = 0
        self._premium_calls = 0
        self._failures = 0
        self._escalations = 0
        self._calls_by_provider: Counter[ProviderName] = Counter()
        self._calls_by_model: Counter[str] = Counter()
        self._retries_by_step: Counter[str] = Counter()
        self._duration_ms = 0
        self._input_tokens = 0
        self._output_tokens = 0
        self._cost_usd = 0.0

    @property
    def budget(self) -> PerRunBudget:
        return self._budget

    def remaining_calls(self) -> int:
        """Report how many provider calls this run may still make."""
        return max(self._budget.maximum_provider_calls - self._provider_calls, 0)

    def remaining_premium_calls(self) -> int:
        """Report how many premium calls this run may still make."""
        return max(self._budget.maximum_premium_calls - self._premium_calls, 0)

    def can_call(self) -> bool:
        return self.remaining_calls() > 0

    def can_use_premium(self) -> bool:
        return self.remaining_premium_calls() > 0

    def retries_for(self, step_id: str) -> int:
        return self._retries_by_step[step_id]

    def can_retry(self, step_id: str) -> bool:
        return self.retries_for(step_id) < self._budget.maximum_retries_per_step

    def ensure_can_call(self, *, tier: ModelTier) -> None:
        """Raise when the next call would exceed a configured limit."""
        if not self.can_call():
            raise BudgetExceededError(
                "This run reached its maximum of "
                f"{self._budget.maximum_provider_calls} provider calls."
            )

        if tier is ModelTier.PREMIUM and not self.can_use_premium():
            raise PremiumApprovalRequiredError(
                "This run reached its maximum of "
                f"{self._budget.maximum_premium_calls} premium calls."
            )

    def record_call(
        self,
        *,
        provider: ProviderName,
        model: str | None,
        tier: ModelTier,
        usage: ProviderUsage | None = None,
        succeeded: bool = True,
    ) -> None:
        """Record one provider call and everything it is known to have used."""
        self._provider_calls += 1
        self._calls_by_provider[provider] += 1
        self._calls_by_model[model or "unspecified"] += 1

        if tier is ModelTier.PREMIUM:
            self._premium_calls += 1

        if not succeeded:
            self._failures += 1

        if usage is not None:
            self._duration_ms += usage.duration_ms
            self._input_tokens += usage.input_tokens or 0
            self._output_tokens += usage.output_tokens or 0
            self._cost_usd += usage.cost_usd or 0.0

    def record_retry(self, step_id: str) -> None:
        self._retries_by_step[step_id] += 1

    def record_escalation(self) -> None:
        self._escalations += 1

    def snapshot(self) -> BudgetSnapshot:
        """Return an immutable view of the current consumption."""
        return BudgetSnapshot(
            provider_calls=self._provider_calls,
            premium_calls=self._premium_calls,
            failures=self._failures,
            escalations=self._escalations,
            calls_by_provider=dict(self._calls_by_provider),
            calls_by_model=dict(self._calls_by_model),
            retries_by_step=dict(self._retries_by_step),
            total_duration_ms=self._duration_ms,
            total_input_tokens=self._input_tokens,
            total_output_tokens=self._output_tokens,
            total_cost_usd=round(self._cost_usd, 6),
        )
