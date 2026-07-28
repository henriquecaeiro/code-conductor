# Model routing

The router is a **pure function** of configuration, request and observed
provider health. No language model is ever asked which language model should
run: that would add cost and non-determinism to a decision that has neither.

```
ModelRoutingRequest ──► ModelRouter.route(health=…) ──► ModelRoutingDecision
```

## Tiers

`config/models.yaml` groups models into four tiers, each an ordered candidate
list. The router picks the first candidate that is enabled, healthy and has a
confirmed model identifier.

| Tier | For |
|---|---|
| `fast` | classification, summarization, triage, contract transformation |
| `balanced` | routine investigation, directed implementation, tests, docs |
| `reasoning` | complex bugs, architecture, deep investigation, critical review |
| `premium` | escalation, deadlock, repeated failures, high-risk change |

## Per role

`config/routing.yaml` gives every role a default tier, an escalation tier and a
fallback chain.

| Role | Default tier | Escalates to | Writes | Independent |
|---|---|---|---|---|
| Product Owner | `fast` | `reasoning` | no | — |
| Investigator | `balanced` | `reasoning` | no | — |
| Implementer | `balanced` | `premium` | **yes** | — |
| Reviewer | `reasoning` | `premium` | no | **yes** |

`distinct_from_implementer: true` on the Reviewer is the important one. Reviewing
a change with the same provider that produced it invites correlated mistakes:
the model tends to accept its own reasoning. When `implementer_provider` is set
on the request, that provider is removed from both the choice and the fallback
chain.

## Escalation

The tier is raised only when there is a reason:

- complexity is `high`, or
- risk is `high`, or
- **two or more** previous failures.

One failure does not escalate. A `premium` decision sets
`escalation_required = true` unless the request already carries
`premium_authorized`, which is what turns a premium run into a human decision.

## Fallback

`fallback_chain` on a decision lists the remaining usable candidates in order.
It is **not** executed automatically. A caller may move to the next entry only
when `should_fall_back()` agrees, and it agrees only when *every* recorded
failure is fallback eligible.

Retrying is pointless — and so is refused — for a legitimately failing test, a
rejected review, a pending approval, a permission denial or an exhausted budget.
A mixed history containing any of those blocks the fallback too.

## Never inventing a model

A candidate is discarded when:

- the provider is excluded, disabled or unhealthy;
- the provider is the Implementer's and the role demands independence;
- the resolved model is `null` (no confirmed identifier);
- the model is absent from the provider allowlist in `config/providers.yaml`;
- the model is absent from `available_models` reported by `health_check()`.

If nothing survives, the router raises `NoAvailableProviderError` rather than
guessing. A provider whose models have not been discovered yet is configured
with an empty allowlist and is simply never chosen.

## Changing the routing

Edit the YAML — no code changes are needed. The loader cross-validates every
tier and fallback candidate against the provider allowlists at startup, so a
typo fails fast with a message naming the tier or role.

To prefer a provider for one run, set `preferred_provider` on the request. To
take one out, use `excluded_providers`.
