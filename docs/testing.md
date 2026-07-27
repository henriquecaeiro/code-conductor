# Testing

There are three suites. Only the first one runs by default, and it never
contacts a provider or spends quota.

| Suite | Marker | Cost | Command |
|---|---|---|---|
| Offline | *(none)* | free | `pytest` |
| Provider smoke | `provider_smoke` | small, real | `pytest -m provider_smoke` |
| End to end | `e2e_real` | minutes, real | `pytest -m e2e_real -s` |

The opt-in markers are deselected in `pyproject.toml`, so `pytest` alone can
never surprise you with a bill.

## Offline suite

```bash
.venv/Scripts/python.exe -m pytest -q
```

Provider behaviour is exercised against **stand-in CLIs**: real subprocesses
that replay captured vendor output (`tests/conftest.py`). That keeps the process
launch, timeout, cancellation and parsing paths honest without a network call.
`fake_cli` replays one fixed response; `fake_cli_sequence` replays a different
one per call, which is how a whole workflow runs offline.

Covered: response normalization, JSON and JSONL parsing, malformed output,
stderr, exit codes, timeout, cancellation, missing executable, missing session,
usage limits, unknown models, fallback eligibility, routing per role, premium
and retry limits, secret redaction, session persistence, resume argument order,
handoff contracts, approvals, worktrees, and the commit and push blocks.

## Provider smoke tests

```bash
.venv/Scripts/python.exe -m pytest -m provider_smoke -s
```

One tiny request per provider, proving the integration really works. Each
provider reports exactly one outcome:

| Outcome | Meaning |
|---|---|
| `PASSED` | returned a validated contract |
| `SKIPPED_NOT_INSTALLED` | the command is not on `PATH` |
| `SKIPPED_NOT_AUTHENTICATED` | installed, but no signed-in session |
| `USAGE_LIMIT_REACHED` | the plan limit was hit |
| `FAILED` | anything else |

An unavailable provider is skipped with its reason — never reported as a pass.

## End-to-end

```bash
.venv/Scripts/python.exe -m pytest -m e2e_real -s
```

Creates a throwaway Git repository containing a real bug (`add` subtracts) and a
test that fails because of it, then drives the whole pipeline. It asserts that:

- the test really fails first;
- the Implementer works only inside an isolated worktree;
- **CodeConductor runs the suite itself** rather than trusting the agent's claim;
- the test file was not modified;
- the main checkout is untouched and still clean;
- the Reviewer ran on a **different provider** than the Implementer;
- the commit is refused without approval and succeeds with it;
- the push stays refused, because a commit approval does not authorize one;
- consumption stayed inside the configured budget.

It skips when fewer than two providers are usable, since review independence
cannot be demonstrated with one.

## Before running the real suites

- Confirm the sessions: `codex login status`, `claude auth status`,
  `cursor-agent status`.
- Make sure the repository has nothing precious uncommitted.
- Keep prompts small and avoid premium models.

If a CLI is installed somewhere unusual, point at it without editing files:

```bash
CODE_CONDUCTOR_CURSOR_COMMAND='C:\path\to\cursor-agent.cmd'
```

## Quality gates

```bash
.venv/Scripts/ruff.exe check .
```

```bash
.venv/Scripts/ruff.exe format --check .
```

```bash
.venv/Scripts/mypy.exe src tests
```

`mypy` runs in strict mode. A `.gitattributes` normalizes line endings to LF so
the formatter check behaves the same on every platform.
