import pytest

from code_conductor.config import default_config_directory, load_config
from code_conductor.config.schema import CodeConductorConfig
from code_conductor.domain.enums import (
    AgentRole,
    ErrorCode,
    ModelTier,
    ProviderName,
)
from code_conductor.domain.providers import ProviderHealth
from code_conductor.routing import (
    Complexity,
    ModelRouter,
    ModelRoutingRequest,
    NoAvailableProviderError,
    RiskLevel,
)

CONFIG = load_config(default_config_directory(), environment={})


def health(
    *providers: ProviderName,
    models: dict[ProviderName, tuple[str, ...]] | None = None,
) -> dict[ProviderName, ProviderHealth]:
    """Build a health map where the listed providers are usable."""
    available = models or {}

    return {
        provider: ProviderHealth(
            provider=provider,
            installed=True,
            authenticated=True,
            version="test",
            available_models=available.get(provider, ()),
        )
        for provider in providers
    }


def unusable(provider: ProviderName) -> ProviderHealth:
    return ProviderHealth(
        provider=provider,
        installed=True,
        authenticated=False,
    )


def router(config: CodeConductorConfig = CONFIG) -> ModelRouter:
    return ModelRouter(config)


def request(role: AgentRole, **kwargs: object) -> ModelRoutingRequest:
    return ModelRoutingRequest(agent_role=role, **kwargs)  # type: ignore[arg-type]


# ----------------------------------------------------------------------
# Tier selection per role
# ----------------------------------------------------------------------


def test_the_product_owner_uses_a_cheap_tier() -> None:
    decision = router().route(
        request(AgentRole.PRODUCT_OWNER),
        health=health(ProviderName.CODEX, ProviderName.CLAUDE),
    )

    assert decision.tier is ModelTier.FAST
    assert decision.escalation_required is False


def test_the_reviewer_defaults_to_a_reasoning_tier() -> None:
    decision = router().route(
        request(AgentRole.REVIEWER),
        health=health(ProviderName.CODEX, ProviderName.CLAUDE),
    )

    assert decision.tier is ModelTier.REASONING


def test_the_implementer_defaults_to_a_balanced_tier() -> None:
    decision = router().route(
        request(AgentRole.IMPLEMENTER),
        health=health(ProviderName.CODEX, ProviderName.CLAUDE),
    )

    assert decision.tier is ModelTier.BALANCED


# ----------------------------------------------------------------------
# Independence between implementation and review
# ----------------------------------------------------------------------


def test_the_reviewer_never_runs_on_the_implementer_provider() -> None:
    decision = router().route(
        request(AgentRole.REVIEWER, implementer_provider=ProviderName.CODEX),
        health=health(ProviderName.CODEX, ProviderName.CLAUDE),
    )

    assert decision.provider is not ProviderName.CODEX
    assert decision.provider is ProviderName.CLAUDE
    assert "independent" in decision.reason


def test_the_reviewer_fallback_chain_excludes_the_implementer() -> None:
    decision = router().route(
        request(AgentRole.REVIEWER, implementer_provider=ProviderName.CLAUDE),
        health=health(ProviderName.CODEX, ProviderName.CLAUDE),
    )

    providers = {step.provider for step in decision.fallback_chain}

    assert ProviderName.CLAUDE not in providers
    assert decision.provider is ProviderName.CODEX


def test_the_implementer_is_not_restricted_by_distinctness() -> None:
    decision = router().route(
        request(AgentRole.IMPLEMENTER, implementer_provider=ProviderName.CLAUDE),
        health=health(ProviderName.CLAUDE),
    )

    assert decision.provider is ProviderName.CLAUDE


# ----------------------------------------------------------------------
# Escalation
# ----------------------------------------------------------------------


def test_high_complexity_escalates_the_tier() -> None:
    decision = router().route(
        request(AgentRole.PRODUCT_OWNER, complexity=Complexity.HIGH),
        health=health(ProviderName.CODEX, ProviderName.CLAUDE),
    )

    assert decision.tier is ModelTier.REASONING
    assert "complexity high" in decision.reason


def test_high_risk_escalates_the_tier() -> None:
    decision = router().route(
        request(AgentRole.INVESTIGATOR, risk=RiskLevel.HIGH),
        health=health(ProviderName.CODEX, ProviderName.CLAUDE),
    )

    assert decision.tier is ModelTier.REASONING


def test_two_failures_escalate_the_tier() -> None:
    decision = router().route(
        request(
            AgentRole.IMPLEMENTER,
            previous_failures=(
                ErrorCode.PROCESS_TIMEOUT,
                ErrorCode.MODEL_RESPONSE_INVALID,
            ),
        ),
        health=health(ProviderName.CODEX, ProviderName.CLAUDE),
    )

    assert decision.tier is ModelTier.PREMIUM
    assert "2 previous failures" in decision.reason


def test_one_failure_does_not_escalate() -> None:
    decision = router().route(
        request(
            AgentRole.IMPLEMENTER,
            previous_failures=(ErrorCode.PROCESS_TIMEOUT,),
        ),
        health=health(ProviderName.CODEX, ProviderName.CLAUDE),
    )

    assert decision.tier is ModelTier.BALANCED


def test_a_premium_tier_requires_authorization() -> None:
    decision = router().route(
        request(AgentRole.IMPLEMENTER, complexity=Complexity.HIGH),
        health=health(ProviderName.CODEX, ProviderName.CLAUDE),
    )

    assert decision.tier is ModelTier.PREMIUM
    assert decision.escalation_required is True


def test_an_authorized_premium_tier_does_not_require_approval() -> None:
    decision = router().route(
        request(
            AgentRole.IMPLEMENTER,
            complexity=Complexity.HIGH,
            premium_authorized=True,
        ),
        health=health(ProviderName.CODEX, ProviderName.CLAUDE),
    )

    assert decision.escalation_required is False


# ----------------------------------------------------------------------
# Availability
# ----------------------------------------------------------------------


def test_an_unhealthy_provider_is_skipped() -> None:
    available = health(ProviderName.CODEX)
    available[ProviderName.CLAUDE] = unusable(ProviderName.CLAUDE)

    decision = router().route(request(AgentRole.IMPLEMENTER), health=available)

    assert decision.provider is ProviderName.CODEX


def test_an_excluded_provider_is_skipped() -> None:
    decision = router().route(
        request(AgentRole.IMPLEMENTER, excluded_providers=(ProviderName.CLAUDE,)),
        health=health(ProviderName.CODEX, ProviderName.CLAUDE),
    )

    assert decision.provider is ProviderName.CODEX


def test_a_preferred_provider_is_used_when_healthy() -> None:
    decision = router().route(
        request(AgentRole.IMPLEMENTER, preferred_provider=ProviderName.CODEX),
        health=health(ProviderName.CODEX, ProviderName.CLAUDE),
    )

    assert decision.provider is ProviderName.CODEX


def test_routing_fails_when_nothing_is_available() -> None:
    with pytest.raises(NoAvailableProviderError, match="No usable provider"):
        router().route(request(AgentRole.IMPLEMENTER), health={})


def test_cursor_is_never_selected_without_a_confirmed_model() -> None:
    # Cursor ships with an empty allowlist, so it must never be chosen even
    # when it reports a healthy, authenticated session.
    decision = router().route(
        request(AgentRole.PRODUCT_OWNER),
        health=health(
            ProviderName.CURSOR,
            ProviderName.CODEX,
            ProviderName.CLAUDE,
        ),
    )

    assert decision.provider is not ProviderName.CURSOR
    assert all(
        step.provider is not ProviderName.CURSOR for step in decision.fallback_chain
    )


def test_a_model_missing_from_provider_health_is_skipped() -> None:
    available = health(
        ProviderName.CLAUDE,
        ProviderName.CODEX,
        models={
            ProviderName.CLAUDE: ("opus",),
            ProviderName.CODEX: ("gpt-5.5",),
        },
    )

    decision = router().route(request(AgentRole.IMPLEMENTER), health=available)

    # Balanced prefers claude/sonnet, but this installation only offers opus.
    assert decision.provider is ProviderName.CODEX
    assert decision.model == "gpt-5.5"


def test_the_router_never_returns_an_unknown_model() -> None:
    decision = router().route(
        request(AgentRole.REVIEWER),
        health=health(ProviderName.CODEX, ProviderName.CLAUDE),
    )
    settings = CONFIG.providers.get(decision.provider)

    assert settings is not None
    assert decision.model in settings.allowed_models


# ----------------------------------------------------------------------
# Fallback eligibility
# ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "code",
    [
        ErrorCode.PROVIDER_NOT_INSTALLED,
        ErrorCode.PROVIDER_NOT_AUTHENTICATED,
        ErrorCode.PROVIDER_USAGE_LIMIT,
        ErrorCode.PROCESS_TIMEOUT,
        ErrorCode.MODEL_NOT_AVAILABLE,
    ],
)
def test_eligible_failures_allow_a_fallback(code: ErrorCode) -> None:
    assert router().should_fall_back(
        request(AgentRole.IMPLEMENTER, previous_failures=(code,))
    )


@pytest.mark.parametrize(
    "code",
    [
        ErrorCode.TEST_FAILURE,
        ErrorCode.REVIEW_REJECTED,
        ErrorCode.HUMAN_APPROVAL_REQUIRED,
        ErrorCode.PERMISSION_DENIED,
        ErrorCode.BUDGET_EXCEEDED,
        ErrorCode.WORKTREE_DIRTY,
    ],
)
def test_ineligible_failures_block_a_fallback(code: ErrorCode) -> None:
    assert not router().should_fall_back(
        request(AgentRole.IMPLEMENTER, previous_failures=(code,))
    )


def test_a_mixed_failure_history_blocks_a_fallback() -> None:
    assert not router().should_fall_back(
        request(
            AgentRole.IMPLEMENTER,
            previous_failures=(ErrorCode.PROCESS_TIMEOUT, ErrorCode.TEST_FAILURE),
        )
    )


def test_no_failure_means_no_fallback() -> None:
    assert not router().should_fall_back(request(AgentRole.IMPLEMENTER))
