# Proof of life

One command drives the entire system against a real repository with a real bug,
using the real provider CLIs.

```bash
python -m code_conductor proof-of-life
```

```bash
python -m code_conductor proof-of-life --mock
```

| Flag | Effect |
|---|---|
| `--mock` | Use the deterministic provider; spends no quota |
| `--keep` | Leave the temporary workspace for inspection |
| `--timeout` | Seconds to wait for the run to stabilise (default 1800) |

## What it does

1. Creates a temporary directory and a throwaway Git repository in it.
2. Writes `add(a, b)` that returns `a - b`, and a test asserting `add(2, 3) == 5`.
3. Commits that as the base, so the bug is really in history.
4. Runs the test and **requires it to fail** — no point proving a fix otherwise.
5. Starts the real application: schema, orchestrator, HTTP API.
6. Creates a run through `POST /api/v1/runs`.
7. Walks all four gates, approving each through the real approval endpoint.
8. Before authorizing the commit, attempts a commit **without** approval and
   requires it to be refused.
9. Runs the fixture test **itself** inside the worktree — the agent's claim is
   not evidence.
10. Reads the run, its steps, events, artifacts and usage back through the API.
11. Consumes the SSE stream and checks the sequence is ordered and complete.
12. Attempts a push with no approval, and again with only the *commit* approval,
    and requires both to be refused.
13. Discards the application object, builds a new one over the same database and
    checks the run is still there.
14. Scans stored artifacts for anything resembling a credential.
15. Confirms the fixture's main checkout is untouched, still on `main`, still
    broken.
16. Removes the temporary workspace.

The CodeConductor repository is **never** the target.

## Reading the output

```
PROOF OF LIFE: PASSED

Fixture repository:              PASSED
Initial failing test:            PASSED
API health:                      PASSED
Database migration:              PASSED
Codex provider:                  PASSED
Cursor provider:                 PASSED
Commit blocked before approval:  PASSED
Tests after implementation:      PASSED
Run completed:                   PASSED
Independent review:              PASSED
Implementation:                  PASSED
Commit after approval:           PASSED
Worktree isolation:              PASSED
Main checkout untouched:         PASSED
SSE events:                      PASSED
Artifacts:                       PASSED
Budget respected:                PASSED
Push blocked:                    PASSED
Persistence after restart:       PASSED
Secret scan:                     PASSED
```

followed by the facts behind those checks: run id, the provider and model that
implemented, the provider and model that reviewed, the commit hash created in
the temporary repository, event and artifact counts, token usage and duration.

Three outcomes exist, and they mean different things:

- **PASSED** — the check was demonstrated.
- **FAILED** — the check ran and did not hold. The proof exits non-zero.
- **SKIPPED** — the check could not apply, with the reason stated. In `--mock`
  mode the commit-dependent checks are skipped because the deterministic
  provider does not modify files. A skipped check is never counted as proof.

## Requirements

Two usable providers, so implementation and review can run on different ones:

```bash
python -m code_conductor doctor
```

```
codex    ready          codex-cli 0.145.0
cursor   ready          2026.07.23-e383d2b
claude   disabled

2 providers ready: implementation and review can differ.
```

With one provider the run still works, but review would share the
implementation's provider and the independence check fails. With none, use
`--mock`.

If a CLI is installed somewhere unusual, point at it without editing files:

```bash
CODE_CONDUCTOR_CURSOR_COMMAND='C:\path\to\cursor-agent.cmd'
```

## Cost

A full real run makes roughly five provider calls — one per stage — against the
`fast`, `balanced` and `reasoning` tiers. It never uses a premium model, and the
budget check asserts it stayed inside the configured limits.

Run it when the integration changed, not on every commit. `--mock` is free and
exercises the same plumbing.
