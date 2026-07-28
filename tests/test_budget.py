import pytest

from code_conductor.config.schema import PerRunBudget
from code_conductor.domain.enums import ModelTier, ProviderName
from code_conductor.domain.providers import ProviderUsage
from code_conductor.routing import (
    BudgetExceededError,
    BudgetLedger,
    PremiumApprovalRequiredError,
)


def ledger(
    *,
    calls: int = 3,
    premium: int = 1,
    retries: int = 1,
) -> BudgetLedger:
    return BudgetLedger(
        PerRunBudget(
            maximum_provider_calls=calls,
            maximum_premium_calls=premium,
            maximum_retries_per_step=retries,
        )
    )


def usage(
    *,
    duration_ms: int = 1_000,
    input_tokens: int = 100,
    output_tokens: int = 50,
    cost_usd: float | None = None,
) -> ProviderUsage:
    return ProviderUsage(
        provider=ProviderName.CODEX,
        model="gpt-5.5",
        duration_ms=duration_ms,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_usd=cost_usd,
    )


def record(
    book: BudgetLedger,
    *,
    tier: ModelTier = ModelTier.BALANCED,
    provider: ProviderName = ProviderName.CODEX,
    model: str = "gpt-5.5",
    succeeded: bool = True,
) -> None:
    book.record_call(
        provider=provider,
        model=model,
        tier=tier,
        usage=usage(),
        succeeded=succeeded,
    )


def test_a_new_ledger_allows_calls() -> None:
    book = ledger()

    assert book.can_call() is True
    assert book.remaining_calls() == 3


def test_calls_are_counted_per_provider_and_model() -> None:
    book = ledger(calls=5)

    record(book, provider=ProviderName.CODEX, model="gpt-5.5")
    record(book, provider=ProviderName.CODEX, model="gpt-5.5")
    record(book, provider=ProviderName.CLAUDE, model="sonnet")

    snapshot = book.snapshot()

    assert snapshot.provider_calls == 3
    assert snapshot.calls_by_provider[ProviderName.CODEX] == 2
    assert snapshot.calls_by_provider[ProviderName.CLAUDE] == 1
    assert snapshot.calls_by_model["gpt-5.5"] == 2


def test_the_call_limit_is_enforced() -> None:
    book = ledger(calls=2)

    record(book)
    record(book)

    assert book.can_call() is False
    assert book.remaining_calls() == 0

    with pytest.raises(BudgetExceededError, match="maximum of 2 provider calls"):
        book.ensure_can_call(tier=ModelTier.BALANCED)


def test_the_premium_limit_is_enforced() -> None:
    book = ledger(calls=10, premium=1)

    book.ensure_can_call(tier=ModelTier.PREMIUM)
    record(book, tier=ModelTier.PREMIUM)

    assert book.can_use_premium() is False

    with pytest.raises(PremiumApprovalRequiredError, match="maximum of 1 premium"):
        book.ensure_can_call(tier=ModelTier.PREMIUM)


def test_a_premium_limit_does_not_block_cheaper_tiers() -> None:
    book = ledger(calls=10, premium=0)

    book.ensure_can_call(tier=ModelTier.BALANCED)

    with pytest.raises(PremiumApprovalRequiredError):
        book.ensure_can_call(tier=ModelTier.PREMIUM)


def test_retries_are_limited_per_step() -> None:
    book = ledger(retries=1)

    assert book.can_retry("implementation") is True

    book.record_retry("implementation")

    assert book.can_retry("implementation") is False
    assert book.retries_for("implementation") == 1
    # A different step keeps its own allowance.
    assert book.can_retry("review") is True


def test_failures_are_counted_separately() -> None:
    book = ledger(calls=5)

    record(book, succeeded=True)
    record(book, succeeded=False)

    snapshot = book.snapshot()

    assert snapshot.provider_calls == 2
    assert snapshot.failures == 1


def test_usage_totals_are_accumulated() -> None:
    book = ledger(calls=5)

    book.record_call(
        provider=ProviderName.CLAUDE,
        model="sonnet",
        tier=ModelTier.BALANCED,
        usage=usage(
            duration_ms=1_500, input_tokens=200, output_tokens=80, cost_usd=0.5
        ),
    )
    book.record_call(
        provider=ProviderName.CLAUDE,
        model="sonnet",
        tier=ModelTier.BALANCED,
        usage=usage(duration_ms=500, input_tokens=50, output_tokens=20, cost_usd=0.25),
    )

    snapshot = book.snapshot()

    assert snapshot.total_duration_ms == 2_000
    assert snapshot.total_input_tokens == 250
    assert snapshot.total_output_tokens == 100
    assert snapshot.total_cost_usd == pytest.approx(0.75)


def test_a_call_without_usage_is_still_counted() -> None:
    book = ledger()

    book.record_call(
        provider=ProviderName.CURSOR,
        model=None,
        tier=ModelTier.FAST,
        usage=None,
    )

    snapshot = book.snapshot()

    assert snapshot.provider_calls == 1
    assert snapshot.calls_by_model["unspecified"] == 1
    assert snapshot.total_cost_usd == 0


def test_escalations_are_recorded() -> None:
    book = ledger()

    book.record_escalation()
    book.record_escalation()

    assert book.snapshot().escalations == 2


def test_a_snapshot_is_immutable() -> None:
    book = ledger(calls=5)
    record(book)

    snapshot = book.snapshot()
    record(book)

    assert snapshot.provider_calls == 1
    assert book.snapshot().provider_calls == 2
