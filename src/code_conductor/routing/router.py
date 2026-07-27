from collections.abc import Mapping

from code_conductor.config.schema import CodeConductorConfig, ModelCandidate
from code_conductor.domain.enums import ModelTier, ProviderName
from code_conductor.domain.providers import ProviderHealth, is_fallback_eligible
from code_conductor.routing.models import (
    TIER_ORDER,
    Complexity,
    ModelRoutingDecision,
    ModelRoutingRequest,
    RiskLevel,
    RoutedModel,
)

ProviderHealthMap = Mapping[ProviderName, ProviderHealth]

ESCALATING_COMPLEXITY = frozenset({Complexity.HIGH})
ESCALATING_RISK = frozenset({RiskLevel.HIGH})


class NoAvailableProviderError(RuntimeError):
    """Raised when no configured provider can serve a routing request."""


class ModelRouter:
    """Chooses a provider and model deterministically.

    No model is ever asked which model to use: the decision is a pure function
    of the configuration, the request and the observed provider health.
    """

    def __init__(self, config: CodeConductorConfig) -> None:
        self._config = config

    def route(
        self,
        request: ModelRoutingRequest,
        *,
        health: ProviderHealthMap,
    ) -> ModelRoutingDecision:
        """Select the provider and model that should serve this request."""
        tier, escalated = self._select_tier(request)

        candidates = self._candidates(request, tier=tier)
        usable = [
            candidate
            for candidate in candidates
            if self._is_usable(candidate, request=request, health=health)
        ]

        if not usable:
            raise NoAvailableProviderError(
                f"No usable provider for role {request.agent_role.value!r} at tier "
                f"{tier.value!r}. Checked: "
                f"{', '.join(sorted({c.provider.value for c in candidates})) or 'none'}."
            )

        chosen = usable[0]
        chain = tuple(
            RoutedModel(
                provider=candidate.provider,
                model=self._model_for(candidate),
                tier=tier,
            )
            for candidate in usable[1:]
        )

        return ModelRoutingDecision(
            provider=chosen.provider,
            model=self._model_for(chosen),
            tier=tier,
            reason=self._reason(request, tier=tier, escalated=escalated),
            fallback_chain=chain,
            escalation_required=(
                tier is ModelTier.PREMIUM and not request.premium_authorized
            ),
        )

    def should_fall_back(self, request: ModelRoutingRequest) -> bool:
        """Report whether the recorded failures justify trying another model."""
        if not request.previous_failures:
            return False

        return all(is_fallback_eligible(code) for code in request.previous_failures)

    # ------------------------------------------------------------------

    def _select_tier(self, request: ModelRoutingRequest) -> tuple[ModelTier, bool]:
        routing = self._config.routing.roles[request.agent_role]
        tier = routing.default_tier

        escalate = (
            request.complexity in ESCALATING_COMPLEXITY
            or request.risk in ESCALATING_RISK
            or len(request.previous_failures) >= 2
        )

        if not escalate:
            return tier, False

        target = routing.escalation_tier

        if target is None:
            index = min(TIER_ORDER.index(tier) + 1, len(TIER_ORDER) - 1)
            target = TIER_ORDER[index]

        if TIER_ORDER.index(target) <= TIER_ORDER.index(tier):
            return tier, False

        return target, True

    def _candidates(
        self,
        request: ModelRoutingRequest,
        *,
        tier: ModelTier,
    ) -> tuple[ModelCandidate, ...]:
        routing = self._config.routing.roles[request.agent_role]
        ordered: list[ModelCandidate] = []

        if request.preferred_provider is not None:
            preferred = [
                candidate
                for candidate in self._config.models.model_tiers[tier].candidates
                if candidate.provider is request.preferred_provider
            ] or [ModelCandidate(provider=request.preferred_provider)]
            ordered += preferred

        ordered += list(self._config.models.model_tiers[tier].candidates)
        ordered += list(routing.fallback)

        deduplicated: list[ModelCandidate] = []
        seen: set[tuple[ProviderName, str | None]] = set()

        for candidate in ordered:
            key = (candidate.provider, candidate.model)
            if key in seen:
                continue

            seen.add(key)
            deduplicated.append(candidate)

        return tuple(deduplicated)

    def _is_usable(
        self,
        candidate: ModelCandidate,
        *,
        request: ModelRoutingRequest,
        health: ProviderHealthMap,
    ) -> bool:
        routing = self._config.routing.roles[request.agent_role]

        if candidate.provider in request.excluded_providers:
            return False

        if (
            routing.distinct_from_implementer
            and request.implementer_provider is not None
            and candidate.provider is request.implementer_provider
        ):
            return False

        settings = self._config.providers.get(candidate.provider)
        if settings is None or not settings.enabled:
            return False

        provider_health = health.get(candidate.provider)
        if provider_health is None or not provider_health.usable:
            return False

        model = self._model_for(candidate)

        if model is None:
            # A provider with no confirmed model cannot be selected: the router
            # never invents an identifier.
            return False

        if settings.allowed_models and model not in settings.allowed_models:
            return False

        if provider_health.available_models and model not in (
            provider_health.available_models
        ):
            return False

        return True

    def _model_for(self, candidate: ModelCandidate) -> str | None:
        if candidate.model is not None:
            return candidate.model

        settings = self._config.providers.get(candidate.provider)

        return settings.default_model if settings is not None else None

    def _reason(
        self,
        request: ModelRoutingRequest,
        *,
        tier: ModelTier,
        escalated: bool,
    ) -> str:
        routing = self._config.routing.roles[request.agent_role]
        parts = [
            f"role {request.agent_role.value} defaults to tier "
            f"{routing.default_tier.value}"
        ]

        if escalated:
            triggers: list[str] = []

            if request.complexity in ESCALATING_COMPLEXITY:
                triggers.append(f"complexity {request.complexity.value}")

            if request.risk in ESCALATING_RISK:
                triggers.append(f"risk {request.risk.value}")

            if len(request.previous_failures) >= 2:
                triggers.append(f"{len(request.previous_failures)} previous failures")

            parts.append(f"escalated to {tier.value} because of {', '.join(triggers)}")

        if routing.distinct_from_implementer and request.implementer_provider:
            parts.append(
                f"excluded {request.implementer_provider.value} to keep review "
                "independent"
            )

        return "; ".join(parts)
