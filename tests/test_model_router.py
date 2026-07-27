import pytest

from code_conductor.config import default_config_directory, load_config
from code_conductor.config.schema import (
    BudgetsConfig,
    CodeConductorConfig,
    ModelCandidate,
    ModelsConfig,
    ProvidersConfig,
    ProviderSettings,
    RoleRouting,
    RoutingConfig,
    TierSettings,
)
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
        health=health(ProviderName.CODEX, ProviderName.CURSOR),
    )

    assert decision.tier is ModelTier.FAST
    assert decision.escalation_required is False


def test_the_reviewer_defaults_to_a_reasoning_tier() -> None:
    decision = router().route(
        request(AgentRole.REVIEWER),
        health=health(ProviderName.CODEX, ProviderName.CURSOR),
    )

    assert decision.tier is ModelTier.REASONING


def test_the_implementer_defaults_to_a_balanced_tier() -> None:
    decision = router().route(
        request(AgentRole.IMPLEMENTER),
        health=health(ProviderName.CODEX, ProviderName.CURSOR),
    )

    assert decision.tier is ModelTier.BALANCED


# ----------------------------------------------------------------------
# Independence between implementation and review
# ----------------------------------------------------------------------


def test_the_reviewer_never_runs_on_the_implementer_provider() -> None:
    decision = router().route(
        request(AgentRole.REVIEWER, implementer_provider=ProviderName.CODEX),
        health=health(ProviderName.CODEX, ProviderName.CURSOR),
    )

    assert decision.provider is not ProviderName.CODEX
    assert decision.provider is ProviderName.CURSOR
    assert "independent" in decision.reason


def test_the_default_pipeline_reviews_codex_work_with_cursor() -> None:
    # The shipped configuration must produce an independent review out of the
    # box: Codex implements, Cursor reviews.
    available = health(ProviderName.CODEX, ProviderName.CURSOR)

    implementation = router().route(request(AgentRole.IMPLEMENTER), health=available)
    review = router().route(
        request(AgentRole.REVIEWER, implementer_provider=implementation.provider),
        health=available,
    )

    assert implementation.provider is ProviderName.CODEX
    assert review.provider is ProviderName.CURSOR


def test_claude_is_not_part_of_the_default_routing() -> None:
    # Claude Code is optional and disabled, so a healthy Claude installation
    # must still never be selected without explicit configuration.
    for role in AgentRole:
        decision = router().route(
            request(role),
            health=health(
                ProviderName.CODEX,
                ProviderName.CURSOR,
                ProviderName.CLAUDE,
            ),
        )

        assert decision.provider is not ProviderName.CLAUDE
        assert all(
            step.provider is not ProviderName.CLAUDE for step in decision.fallback_chain
        )


def test_the_reviewer_fallback_chain_excludes_the_implementer() -> None:
    decision = router().route(
        request(AgentRole.REVIEWER, implementer_provider=ProviderName.CURSOR),
        health=health(ProviderName.CODEX, ProviderName.CURSOR),
    )

    providers = {step.provider for step in decision.fallback_chain}

    assert ProviderName.CURSOR not in providers
    assert decision.provider is ProviderName.CODEX


def test_the_implementer_is_not_restricted_by_distinctness() -> None:
    decision = router().route(
        request(AgentRole.IMPLEMENTER, implementer_provider=ProviderName.CODEX),
        health=health(ProviderName.CODEX),
    )

    assert decision.provider is ProviderName.CODEX


# ----------------------------------------------------------------------
# Escalation
# ----------------------------------------------------------------------


def test_high_complexity_escalates_the_tier() -> None:
    decision = router().route(
        request(AgentRole.PRODUCT_OWNER, complexity=Complexity.HIGH),
        health=health(ProviderName.CODEX, ProviderName.CURSOR),
    )

    assert decision.tier is ModelTier.REASONING
    assert "complexity high" in decision.reason


def test_high_risk_escalates_the_tier() -> None:
    decision = router().route(
        request(AgentRole.INVESTIGATOR, risk=RiskLevel.HIGH),
        health=health(ProviderName.CODEX, ProviderName.CURSOR),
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
        health=health(ProviderName.CODEX, ProviderName.CURSOR),
    )

    assert decision.tier is ModelTier.PREMIUM
    assert "2 previous failures" in decision.reason


def test_one_failure_does_not_escalate() -> None:
    decision = router().route(
        request(
            AgentRole.IMPLEMENTER,
            previous_failures=(ErrorCode.PROCESS_TIMEOUT,),
        ),
        health=health(ProviderName.CODEX, ProviderName.CURSOR),
    )

    assert decision.tier is ModelTier.BALANCED


def test_a_premium_tier_requires_authorization() -> None:
    decision = router().route(
        request(AgentRole.IMPLEMENTER, complexity=Complexity.HIGH),
        health=health(ProviderName.CODEX, ProviderName.CURSOR),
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
        health=health(ProviderName.CODEX, ProviderName.CURSOR),
    )

    assert decision.escalation_required is False


# ----------------------------------------------------------------------
# Availability
# ----------------------------------------------------------------------


def test_an_unhealthy_provider_is_skipped() -> None:
    available = health(ProviderName.CODEX)
    available[ProviderName.CURSOR] = unusable(ProviderName.CURSOR)

    decision = router().route(request(AgentRole.IMPLEMENTER), health=available)

    assert decision.provider is ProviderName.CODEX


def test_an_excluded_provider_is_skipped() -> None:
    decision = router().route(
        request(AgentRole.IMPLEMENTER, excluded_providers=(ProviderName.CURSOR,)),
        health=health(ProviderName.CODEX, ProviderName.CURSOR),
    )

    assert decision.provider is ProviderName.CODEX


def test_a_preferred_provider_is_used_when_healthy() -> None:
    decision = router().route(
        request(AgentRole.IMPLEMENTER, preferred_provider=ProviderName.CODEX),
        health=health(ProviderName.CODEX, ProviderName.CURSOR),
    )

    assert decision.provider is ProviderName.CODEX


def test_routing_fails_when_nothing_is_available() -> None:
    with pytest.raises(NoAvailableProviderError, match="No usable provider"):
        router().route(request(AgentRole.IMPLEMENTER), health={})


def config_without_confirmed_models() -> CodeConductorConfig:
    """Build a config whose second provider has no discovered model."""
    return CodeConductorConfig(
        providers=ProvidersConfig(
            providers=(
                ProviderSettings(
                    name=ProviderName.CODEX,
                    command="codex",
                    allowed_models=("gpt-5.5",),
                    default_model="gpt-5.5",
                ),
                ProviderSettings(
                    name=ProviderName.CURSOR,
                    command="cursor-agent",
                    allowed_models=(),
                    default_model=None,
                ),
            )
        ),
        models=ModelsConfig(
            model_tiers={
                ModelTier.FAST: TierSettings(
                    candidates=(
                        ModelCandidate(provider=ProviderName.CURSOR),
                        ModelCandidate(provider=ProviderName.CODEX, model="gpt-5.5"),
                    )
                ),
                ModelTier.BALANCED: TierSettings(),
                ModelTier.REASONING: TierSettings(),
                ModelTier.PREMIUM: TierSettings(),
            }
        ),
        routing=RoutingConfig(
            roles={role: RoleRouting(default_tier=ModelTier.FAST) for role in AgentRole}
        ),
        budgets=BudgetsConfig(),
    )


def test_a_provider_without_a_confirmed_model_is_never_selected() -> None:
    # Cursor is first in the tier but has no discovered identifier, so the
    # router must skip it rather than invent one.
    decision = ModelRouter(config_without_confirmed_models()).route(
        request(AgentRole.PRODUCT_OWNER),
        health=health(ProviderName.CURSOR, ProviderName.CODEX),
    )

    assert decision.provider is ProviderName.CODEX
    assert decision.model == "gpt-5.5"
    assert all(
        step.provider is not ProviderName.CURSOR for step in decision.fallback_chain
    )


def test_routing_fails_when_no_provider_has_a_confirmed_model() -> None:
    with pytest.raises(NoAvailableProviderError):
        ModelRouter(config_without_confirmed_models()).route(
            request(AgentRole.PRODUCT_OWNER),
            health=health(ProviderName.CURSOR),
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
        health=health(ProviderName.CODEX, ProviderName.CURSOR),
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
