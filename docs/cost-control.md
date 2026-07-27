# Cost control

Every supported provider is billed through a **subscription**, not per token.
None of them exposes a reliable monetary balance for a plan, so CodeConductor
does not pretend to know one. It enforces limits on what it can actually
measure locally.

## What is recorded

`BudgetLedger` tracks, per run:

- provider calls, and calls broken down by provider and by model;
- premium calls;
- retries per step;
- failures and escalations;
- duration, input and output tokens as reported by the CLI;
- `total_cost_usd`, only when a CLI actually reports a cost.

Claude Code returns `total_cost_usd`. Codex and Cursor report token counts but
no cost, so the total stays at zero rather than being estimated from invented
prices.

## Limits

`config/budgets.yaml`:

```yaml
per_run:
  maximum_provider_calls: 12
  maximum_premium_calls: 1
  maximum_retries_per_step: 1
```

`ensure_can_call(tier=…)` raises before the call happens:

- `BudgetExceededError` when the run is out of provider calls;
- `PremiumApprovalRequiredError` when a premium call is needed and none is left.

A premium limit never blocks a cheaper tier.

Override the premium allowance without editing files:

```bash
CODE_CONDUCTOR_MAX_PREMIUM_CALLS=0
```

## Where each plan is spent

```yaml
providers:
  codex:
    reserve_for: [deep_investigation, independent_review, difficult_debugging]
  cursor:
    default_for: [product_owner, routine_investigation, routine_implementation]
  claude:
    default_for: [implementation, codebase_reasoning, review_fallback]
```

The ChatGPT plan behind Codex has a finite quota, so it is reserved for work
that earns it — deep investigation, independent review, hard debugging — rather
than spent on triage. Cursor Pro limits vary over time and are best used for
routine, cheaper steps. Claude Code is the default implementer.

## Stopping for a human

The run stops and asks rather than spending more when:

- the premium allowance is exhausted;
- the same step keeps failing;
- every provider is unavailable;
- a plan limit is suspected (`PROVIDER_USAGE_LIMIT`);
- the next step would need a more expensive provider;
- the user has to weigh cost against quality.

## Rate limits

CodeConductor never works around a provider rate limit. It does not create extra
accounts, extra sessions or parallel processes to get more quota. A usage limit
is surfaced as `PROVIDER_USAGE_LIMIT`, which is fallback eligible — another
provider may serve the step — but never retried in a loop against the limit.

## Spending less

- Keep the Product Owner on the `fast` tier; it does not need reasoning.
- Do not escalate on a single failure — the default already requires two.
- Use `mock` for development and for anything that does not need a real model.
- Keep the offline suite offline: it never contacts a provider.
- Prefer deterministic tools over models. Lint, type checking and tests answer
  their own questions; the routing config deliberately has no LLM step for them.
- Run the real smoke tests only when the integration itself changed.
