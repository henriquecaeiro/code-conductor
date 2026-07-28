# HTTP API

Everything CodeConductor does is reachable over HTTP. The interactive
documentation is generated from the code at `/docs`, and the OpenAPI schema at
`/openapi.json`.

```bash
python -m code_conductor serve
```

Base URL in the examples: `http://127.0.0.1:8000`.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Liveness — the process is up |
| `GET` | `/ready` | Readiness — storage answers, providers probed |
| `GET` | `/api/v1/runtime/catalog` | Valid provider, model and effort options |
| `POST` | `/api/v1/runs` | Create a run from an informal request |
| `GET` | `/api/v1/runs` | List runs, filterable by status |
| `GET` | `/api/v1/runs/{run_id}` | The run and every report it produced |
| `GET` | `/api/v1/runs/{run_id}/state` | Current stage, active agent, step history |
| `GET` | `/api/v1/runs/{run_id}/execution-configuration` | Stored requested/effective profiles |
| `PUT` | `/api/v1/runs/{run_id}/execution-configuration` | Replace profiles before the first step |
| `GET` | `/api/v1/runs/{run_id}/events` | Persisted events, pageable |
| `GET` | `/api/v1/runs/{run_id}/events/stream` | Live events over SSE |
| `GET` | `/api/v1/runs/{run_id}/artifacts` | Artifacts with hash and size |
| `GET` | `/api/v1/runs/{run_id}/approvals` | Every gate, open or decided |
| `GET` | `/api/v1/runs/{run_id}/usage` | Consumption against the configured limits |
| `POST` | `/api/v1/runs/{run_id}/cancel` | Cancel and stop any provider process |
| `POST` | `/api/v1/runs/{run_id}/resume` | Continue a paused or restarted run |
| `GET` | `/api/v1/approvals/{approval_id}` | Read a gate and its decision |
| `POST` | `/api/v1/approvals/{approval_id}/approve` | Approve and continue |
| `POST` | `/api/v1/approvals/{approval_id}/reject` | Reject and leave it stopped |

## Creating a run

```bash
curl -sX POST http://127.0.0.1:8000/api/v1/runs -H 'Content-Type: application/json' -d '{"user_request":"The add() function subtracts instead of adding. Fix it without changing the test.","repository_path":"C:/DEV/my-project","max_attempts":2}'
```

```json
{
  "run_id": "3e115fb3-eada-408a-99e3-6ca205d473d0",
  "status": "created",
  "current_stage": "product_owner",
  "attempt": 1,
  "max_attempts": 2
}
```

A run is driven **outside the request**. The call returns as soon as the run is
recorded, because a provider CLI takes minutes and an HTTP request must not wait
on one. Pass `"autostart": false` to create a run without starting it.

## Watching progress

```bash
curl -s http://127.0.0.1:8000/api/v1/runs/$RUN_ID/state
```

`state` is the operator's view: the current stage, the step running right now,
and every step with the provider, model, tier and the routing reason behind it.

```json
{
  "status": "waiting_approval",
  "current_stage": "review",
  "active_step": null,
  "steps": [
    {
      "stage": "implementation",
      "role": "implementer",
      "status": "completed",
      "provider": "codex",
      "model": "gpt-5.5",
      "tier": "balanced",
      "routing_reason": "role implementer defaults to tier balanced",
      "duration_ms": 361515
    }
  ]
}
```

## Approving

A run stops at four gates: `specification`, `implementation_plan`, `release` and
`commit`. Each one appears as `pending_approval` and as an `approval_required`
event.

```bash
curl -sX POST http://127.0.0.1:8000/api/v1/approvals/$APPROVAL_ID/approve -H 'Content-Type: application/json' -d '{"decided_by":"henrique","comment":"Scope looks right."}'
```

```bash
curl -sX POST http://127.0.0.1:8000/api/v1/approvals/$APPROVAL_ID/reject -H 'Content-Type: application/json' -d '{"decided_by":"henrique","comment":"Out of scope."}'
```

Approving resumes the run automatically. Rejecting leaves it stopped — the
planner will ask for the same gate again rather than proceeding.

A gate is decided **once**. A second decision returns `409` with
`approval_already_decided`, so a rejection cannot be quietly overwritten.

## Cancelling and resuming

```bash
curl -sX POST http://127.0.0.1:8000/api/v1/runs/$RUN_ID/cancel -H 'Content-Type: application/json' -d '{"reason":"No longer needed."}'
```

```bash
curl -sX POST http://127.0.0.1:8000/api/v1/runs/$RUN_ID/resume
```

Cancelling is cooperative: it flags the run and kills the provider process tree
that is running. Resuming a `completed` or `cancelled` run returns `409` with
`run_not_resumable`.

## Usage

```bash
curl -s http://127.0.0.1:8000/api/v1/runs/$RUN_ID/usage
```

```json
{
  "provider_calls": 5,
  "premium_calls": 0,
  "maximum_provider_calls": 12,
  "maximum_premium_calls": 1,
  "total_input_tokens": 61240,
  "total_output_tokens": 2183,
  "total_cost_usd": null
}
```

`total_cost_usd` is `null` when no CLI reported a cost. Codex and Cursor report
tokens but not money for a subscription plan, and CodeConductor does not invent
a price to fill the field.

## Errors

Every failure returns the same shape.

```json
{
  "code": "approval_already_decided",
  "message": "Approval 9d1f… was already approved.",
  "details": {}
}
```

| Status | `code` | When |
|---|---|---|
| `404` | `run_not_found` | Unknown run id |
| `404` | `approval_not_found` | Unknown approval id |
| `409` | `approval_already_decided` | The gate was decided already |
| `409` | `run_not_resumable` | The run is completed or cancelled |
| `422` | `validation_error` | The payload failed validation |
| `422` | `repository_not_found` | `repository_path` is not a directory |

## Concurrency

Transitions are serialized per run, so an approval arriving while a transition
is in flight cannot interleave two writers. A run has at most one driver:
scheduling a new one replaces the previous.

Cancellation deliberately runs outside that lock — it has to be able to
interrupt work that is already in progress.
