# Implementation progress

Where the project stands, what is proven, and what is not.

## Status

**MVP complete and demonstrable.** A run can be created over HTTP, watched
live, approved stage by stage, cancelled, resumed and recovered after a restart.
Implementation happens in an isolated Git worktree, review runs on a different
provider, and commit and push are separate human authorizations.

## Delivered

| Block | State | Proven by |
|---|---|---|
| Domain contracts | done | `tests/test_*_models.py`, `test_domain_*.py` |
| Configuration | done | `tests/test_config.py` |
| Mock provider | done | `tests/test_mock_agent_provider.py` |
| Codex CLI provider | done | `tests/test_cli_providers.py`, real smoke |
| Cursor CLI provider | done | `tests/test_cli_providers.py`, real smoke |
| Claude Code provider | optional, disabled | `tests/test_cli_providers.py` |
| Model router | done | `tests/test_model_router.py` |
| Budget ledger | done | `tests/test_budget.py` |
| Secret redaction | done | `tests/test_redaction.py` |
| Structured output recovery | done | `tests/test_json_output.py` |
| Persistence + migrations | done | `tests/test_persistence.py` |
| Planner (transition function) | done | `tests/test_planner.py` |
| Orchestrator | done | `tests/test_orchestrator.py` |
| Worktree isolation | done | `tests/test_worktree.py` |
| Approval gates | done | `test_worktree.py`, `test_orchestrator.py`, `test_api.py` |
| REST API | done | `tests/test_api.py` |
| SSE streaming | done | `tests/test_api.py` |
| Cancellation and resume | done | `test_orchestrator.py`, `test_api.py` |
| Artifacts | done | `test_orchestrator.py`, `test_api.py` |
| CLI (`migrate/serve/doctor/proof-of-life`) | done | manual + proof of life |
| Proof of life | done | `python -m code_conductor proof-of-life` |
| Documentation | done | `docs/` |

## Bugs found by running the real thing

These were not found by tests written against assumptions. They were found by
executing the system against real CLIs, which is why the real suites exist.

1. **`codex login status` writes to stderr**, not stdout. The auth probe read
   only stdout and reported an authenticated session as signed out.
2. **`codex exec resume` rejects options placed after the session id.** Every
   correction attempt failed with "unexpected argument --sandbox" and masked the
   original result.
3. **`codex exec resume` accepts neither `--sandbox` nor `--cd`** — it continues
   the original session, which already carries both.
4. **A global `model_reasoning_effort = "max"`** in `~/.codex/config.toml` is
   accepted by `gpt-5.6-terra` and rejected with a 400 by `gpt-5.5` and
   `gpt-5.4-mini`. Routing must not depend on ambient user config, so the effort
   is now pinned per provider.
5. **An unexpected error inside a run driver was swallowed**, leaving the run
   waiting forever for a transition that would never come — indistinguishable
   from slow work. It now lands in a terminal state.
6. **A destructive git verb could hide behind a global option that consumes its
   value**: `git -c core.pager=cat reset --hard` passed the guard.
7. **Concurrent transitions could interleave** when an approval arrived while a
   transition was in flight. Transitions are now serialized per run.
8. **Cursor requires workspace trust** for non-interactive use. `--trust` is
   passed; `--force` / `--yolo` deliberately are not.

## Findings from the independent review

Cursor reviewed the change with no knowledge of how it was written, and
rejected it. Every blocking finding was fixed, each with a regression test in
`tests/test_review_fixes.py`.

| Finding | Fix |
|---|---|
| Review independence was recomputed from the router, so it could pick a different provider than the one that actually implemented | Read the provider from the recorded implementation step |
| An agent with shell access could run `git commit` itself; neither Codex nor Cursor exposes a per-command denylist | Detect a task branch that moved on its own and stop the run |
| Persisted error text and event messages bypassed redaction | Redact both; also un-anchor the pattern, since a secret assignment quoted inside a message used to survive |
| The commit transition was not crash-idempotent | Recognise an existing commit on resume instead of retrying and failing on a clean worktree |
| A dropped live event advanced the SSE cursor past it | Recover the missing range from storage whenever a gap appears |
| Events were broadcast before their transaction committed | Broadcast from an outbox drained after commit |
| Waiting on the subscription with a timeout cancelled it, ending an idle stream at its first heartbeat | Wait on a queue instead of an async generator |

Findings accepted as limitations rather than fixed:

- **No API authentication**, and `decided_by` is client-supplied. The API is
  scoped to localhost. Real multi-user approval would need authentication and a
  verified identity — recorded in the roadmap.
- **Workflow-global artifact ids.** Identical content in two runs shares an id.
  That is intentional deduplication today; scoping ids per run is roadmapped.
- **Background tasks are cancelled without awaiting cleanup** when a run is
  replaced or the app shuts down. The provider process tree is still killed via
  the cancellation token.

## Known limitations

- **Claude Code is optional and disabled.** It is installed on the development
  host but not signed in, so it is absent from the default routing. Sign in with
  `claude auth login` and set `CODE_CONDUCTOR_CLAUDE_ENABLED=true` to include it.
- **Single process.** One process owns its runs. The event broker is in-process;
  the database is the durable log. Horizontal scaling would need a shared bus.
- **SQLite by default.** PostgreSQL needs only a URL change, but is untested.
- **No authentication on the API.** It is meant for localhost. Do not expose it.
- **Cost is only reported when a CLI reports it.** Codex and Cursor return token
  counts but no money for a subscription plan, so `total_cost_usd` stays `null`
  rather than being estimated from invented prices.
- **The correction loop retries the implementation, not the investigation.** A
  wrong root cause is escalated to a human rather than re-investigated
  automatically.
- **Windows note:** installing a CLI from inside a packaged (Store) application
  writes into that app's virtualised `%LOCALAPPDATA%`, where other processes
  cannot find it. Install from a normal terminal, or point at the real path with
  `CODE_CONDUCTOR_<PROVIDER>_COMMAND`.

## Roadmap

1. API authentication and a verified approver identity, before this runs
   anywhere but localhost.
2. Re-investigation as an escalation path before giving up on a run.
3. Provider session resume across attempts, using the persisted session ids.
4. Workflow-scoped artifact ids.
5. Awaiting background task cleanup on shutdown rather than cancelling.
6. A minimal web UI over the existing SSE stream.
7. PostgreSQL verification and a concurrency test at scale.
8. Diff artifacts captured per attempt, not only the final one.
