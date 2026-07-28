# Runtime configuration

Every run stores one profile per workflow stage in `run_stage_profiles`.
Profiles are immutable once the first step starts, which makes provider and
model choices reproducible after restarts, approvals, retries and resume.

## Automatic mode

Automatic is the default and preserves `ModelRouter`: tiers, budgets,
availability, escalation and fallback candidates remain configured globally.
The effective provider, model and effort are recorded immediately before each
step executes.

## Custom mode

Custom mode accepts exact profiles for Product Owner, Investigation,
Implementation and Review. Final Summary may have its own profile; when absent,
it inherits Product Owner. The backend validates enabled/healthy provider,
allowlisted/available model and confirmed effort before persisting. The
Reviewer cannot share the Implementer's provider. A selection that becomes
unavailable later fails with `custom_runtime_unavailable`; no substitute is
chosen.

Configuration can be replaced with
`PUT /api/v1/runs/{run_id}/execution-configuration` only while the run is
`created` and has no steps. Read it with the corresponding `GET`.

## Capabilities

`config/model_capabilities.yaml` is the source of truth. Add a model only after
the installed CLI reports its identifier and add an effort only after the
installed version accepts it.

- Codex receives a validated canonical effort through the CLI configuration
  argument `model_reasoning_effort`.
- Cursor exposes effort in model identifiers and has no separate confirmed
  effort flag in this integration, so selected Cursor models expose only
  `automatic` ("controlled by provider").

The runtime catalog at `GET /api/v1/runtime/catalog` intersects configuration,
health and discovered models. It never returns executable paths, commands,
credentials or unconfirmed identifiers.
