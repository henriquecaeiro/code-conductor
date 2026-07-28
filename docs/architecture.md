# Architecture

CodeConductor turns an informal request into a reviewed, approved change. The
orchestration is deterministic; only the *content* of each step comes from a
model.

```
USER
 └─► Product Owner ──► Investigator ──► Implementer ──► Reviewer
                                            │              │
                                    (isolated worktree)     │
                                                            ▼
                                                   HUMAN APPROVAL
                                                            │
                                                          COMMIT
                                                            │
                                              PUSH (separate authorization)
```

## Layers

| Package | Responsibility |
|---|---|
| `domain` | Contracts and invariants. Knows nothing about any CLI. |
| `providers` | Runs agents on local CLIs and normalizes what comes back. |
| `routing` | Chooses provider and model; tracks consumption. |
| `git` | Isolated worktrees, and the commit and push gates. |
| `workflows` | The LangGraph state machine driving the roles. |
| `config` | YAML configuration with environment overrides. |
| `api` | HTTP surface. |

The dependency direction is one-way: `domain` never imports `providers`, and
`providers` never leaks a vendor flag into the domain. Roles are expressed as
permission *profiles*; each provider translates a profile into its own flags.

## The orchestrator is not a model

State transitions are a LangGraph graph, not a prompt. A model is never asked
what to do next, which model to use, or whether a gate has been passed. Those
decisions are cheap, must be reproducible, and must be auditable — three things
a language model is bad at. Models are used only to produce the content of a
step, and every piece of that content is validated against a schema.

Likewise, anything a conventional tool can decide is decided by that tool:
linting, type checking and tests answer their own questions.

## Roles

**Product Owner** — turns the request into a testable specification: objective,
scope, out of scope, context, constraints, risks, acceptance criteria. Reads
only.

**Investigator** — reproduces the problem, finds the root cause, gathers
evidence and proposes a plan. Reads and runs diagnostics; never edits.

**Implementer** — implements the approved scope inside an isolated worktree,
creates or updates tests, and runs them. Never commits.

**Reviewer** — checks the diff against the acceptance criteria, looks for
regressions and security problems, and reports findings instead of fixing them.
Runs on a *different provider* than the Implementer so mistakes do not
correlate. It receives the specification, the investigation, the diff, the tests
and the evidence — not the Implementer's raw conversation.

## Contracts

Every step returns a validated Pydantic model, not free text:
`TaskSpecification`, `InvestigationReport`, `ImplementationReport`,
`ReviewReport`, `FinalSummary`. Supporting contracts cover agent requests and
responses, evidence, artifacts, commands, test results, approvals, provider
usage, provider sessions and provider health.

Reports carry conclusions, evidence, commands, results, risks and short
justifications. They deliberately do **not** carry raw chain of thought.

## Sessions

There is no single giant conversation. Each role gets its own provider session,
tracked as a `ProviderSession` with its id, provider, model, role, workflow,
timestamps and status. A retry may resume the same session when that is safe; a
change of provider always starts a new one. Handoffs between roles are explicit,
structured documents.

## Verification is ours

The Implementer reports which tests it ran, but CodeConductor runs them itself
and believes the exit code, not the report. The end-to-end test asserts exactly
this: the fixture suite is executed before and after, independently of what the
agent claimed.

## Failure handling

Failures map to stable `ErrorCode` values carrying the provider, model,
retryability, sanitized output, exit code, duration and attempt. Fallback to
another provider happens only for errors where a different model could
plausibly help — never for a legitimately failing test, a rejected review or a
pending approval.

## Current state

Implemented: domain contracts, the mock provider, the three CLI providers, the
deterministic router, the budget ledger, worktree isolation, the commit and push
gates, the linear LangGraph workflow with per-role providers, configuration, the
offline suite, the provider smoke tests and the real end-to-end run.

Not yet implemented: run persistence, the HTTP run/approval endpoints and the
SSE event stream. The event vocabulary they will emit already exists as
`WorkflowEventType` in the domain.
