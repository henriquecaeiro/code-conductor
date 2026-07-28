# Providers

## Per-run selection and reasoning effort

The global allowlist remains in `config/providers.yaml`; confirmed model effort
capabilities live in `config/model_capabilities.yaml`. The API exposes their
health-filtered intersection at `GET /api/v1/runtime/catalog`.

Automatic runs keep deterministic routing and fallback. Custom runs pin the
exact provider/model/effort for each stage and deliberately disable silent
fallback. Cursor models currently expose only `automatic`, because the
installed Cursor CLI encodes effort in model identifiers rather than offering
a separately confirmed effort flag. Codex effort is translated by the Codex
adapter only after catalog validation.

CodeConductor runs agents through **CLIs that are already installed and signed
in on the machine**. It never calls a paid HTTP API, never asks for an API key
and never automates a graphical interface.

| Provider | Command | Authenticates with | Non-interactive entry point |
|---|---|---|---|
| `mock` | — | nothing | in-process fixtures |
| `codex` | `codex` | ChatGPT plan (`codex login`) | `codex exec` |
| `claude` | `claude` | Claude subscription (`claude auth login`) | `claude --print` |
| `cursor` | `cursor-agent` | Cursor account (`cursor-agent login`) | `cursor-agent --print` |

None of these is mandatory. The project runs with only the mock, with a single
CLI, or with any combination.

## Why no API

- `OPENAI_API_KEY` is **not** required. Codex is reached only through the local
  CLI, which uses the ChatGPT session. A ChatGPT Plus plan does not grant
  general API credit, so an API integration would simply not work.
- `ANTHROPIC_API_KEY` is **not** required. Claude Code authenticates with the
  user's own subscription.
- `CURSOR_API_KEY` is **not** required while a local Cursor session exists.

`tests/test_provider_smoke.py::test_no_paid_api_key_is_required` asserts none of
those variables is set while the providers report healthy sessions.

## Installing and signing in

```bash
npm install -g @openai/codex
codex login
```

```bash
npm install -g @anthropic-ai/claude-code
claude auth login
```

```powershell
irm 'https://cursor.com/install?win32=true' | iex
cursor-agent login
```

Each login opens a browser. There is no headless alternative, and CodeConductor
never handles the credentials itself.

> **Windows note.** Install the CLIs from a normal terminal. Running an
> installer from inside a packaged (Store) application writes into that app's
> virtualised `%LOCALAPPDATA%`, so other processes will not find the binary on
> `PATH`. If that happens, point CodeConductor at the real path with
> `CODE_CONDUCTOR_CURSOR_COMMAND`, or reinstall from a normal terminal.

## Checking what is available

`health_check()` never guesses. It resolves the command on `PATH`, reads the
version, asks the CLI itself whether a session exists, and reports what the
installation actually supports.

```python
import asyncio

from code_conductor.config import load_config
from code_conductor.domain.enums import ProviderName
from code_conductor.providers import create_agent_provider

provider = create_agent_provider(ProviderName.CODEX, config=load_config())
print(asyncio.run(provider.health_check()))
```

The probes are free — they spend no model quota:

| Provider | Version probe | Session probe | Notes |
|---|---|---|---|
| `codex` | `codex --version` | `codex login status` | reports on **stderr** |
| `claude` | `claude --version` | `claude auth status` | returns JSON with `loggedIn` |
| `cursor` | `cursor-agent --version` | `cursor-agent status` | prints `Not logged in` when signed out |

A provider that is not installed, or installed but signed out, is reported as
unusable and the router skips it. It is never reported as a success.

## Discovering models

CodeConductor never invents a model identifier. `config/providers.yaml` holds an
allowlist per provider, and the router refuses any candidate that is not in it.
An installation with no confirmed model can be configured with an empty list and
will simply never be selected.

The identifiers currently recorded were read from the installations themselves:

- **Codex** — from the CLI's own model cache (`gpt-5.6-sol`, `gpt-5.6-terra`,
  `gpt-5.6-luna`, `gpt-5.5`, `gpt-5.4`, `gpt-5.4-mini`).
- **Claude Code** — the aliases documented by `claude --help` (`sonnet`, `opus`).
- **Cursor** — reported by `cursor-agent models` on the signed-in account.

## Flags, and why these ones

Every flag below was confirmed against the installed CLI with `--help` before
being used. Nothing is carried over from older versions.

### Codex

```
codex exec --json --skip-git-repo-check --sandbox <mode> [--model M] [--cd DIR] -
```

- `--json` emits a JSONL event stream carrying the agent message, the thread id
  and token usage.
- `--sandbox read-only` for the Product Owner, Investigator and Reviewer;
  `workspace-write` only for the Implementer.
- `-` reads the prompt from **stdin**, so no shell quoting can corrupt it.
- `--dangerously-bypass-approvals-and-sandbox` is never passed.
- Resuming uses `codex exec resume [OPTIONS] <SESSION_ID>`. That subcommand
  accepts neither `--sandbox` nor `--cd` — it continues the original session,
  which already carries both — and it rejects options placed after the id.
- `--output-schema` exists but is unused: the CodeConductor contracts rely on
  JSON Schema keywords that strict structured output rejects, so the schema
  travels in the prompt instead.

### Claude Code

```
claude --print --output-format json --permission-mode <mode> \
       --tools <list> --allowedTools <list> --disallowedTools <list> \
       [--model M] [--session-id UUID | --resume ID] [--add-dir DIR]
```

- `--tools` is the hard capability boundary: read-only roles never load `Edit`
  or `Write`, so no prompt for them can even occur.
- `--permission-mode plan` for read-only roles, `acceptEdits` for the
  Implementer. `bypassPermissions` and `--dangerously-skip-permissions` are
  never used.
- `--disallowedTools` denies `git commit`, `git push`, `git reset`,
  `git checkout`, `git rebase` and `git clean` for **every** role.
- This version has no `--max-turns`; the timeout bounds the run instead.

### Cursor

```
cursor-agent --print --output-format json --trust [--mode plan] \
             [--model M] [--resume ID] [--workspace DIR]
```

- `--mode plan` is read-only, used for every role except the Implementer.
- `--trust` only marks the workspace as trusted so a non-interactive run can
  start. It is **not** `--force` / `--yolo`, which pre-approve command
  execution; those are never passed.
- Usage counters arrive in camelCase (`inputTokens`, `cacheReadTokens`).

## Permissions

Permissions come from the agent role, never from provider vocabulary
(`src/code_conductor/providers/permissions.py`). Each provider translates the
profile into its own flags.

| Role | Reads | Diagnostics & tests | Writes | Commit | Push |
|---|---|---|---|---|---|
| Product Owner | yes | no | no | no | no |
| Investigator | yes | yes | no | no | no |
| Implementer | yes | yes | **worktree only** | no | no |
| Reviewer | yes | yes | no | no | no |

No agent may commit or push, ever. Those are performed by CodeConductor after a
human approval — see [approvals.md](approvals.md).

## Structured output

Providers return free text, so the response goes through a fixed pipeline:

1. the prompt carries the JSON Schema of the expected contract;
2. the reply is parsed directly, then from a fenced block, then from a balanced
   `{...}` span (quote- and escape-aware);
3. the payload is validated against its Pydantic model;
4. on failure **one** correction attempt is made, resuming the same session;
5. if it still fails, `MODEL_RESPONSE_INVALID` is reported.

There is no "fix your JSON" loop.

## Errors

Every failure maps onto a stable code (`ErrorCode`). Classification reads the
exit code, the timeout and cancellation flags, and the sanitized output.

| Code | Retryable | Fallback eligible |
|---|---|---|
| `PROVIDER_NOT_INSTALLED` | no | yes |
| `PROVIDER_NOT_AUTHENTICATED` | no | yes |
| `PROVIDER_UNAVAILABLE` | yes | yes |
| `PROVIDER_USAGE_LIMIT` | no | yes |
| `MODEL_NOT_AVAILABLE` | no | yes |
| `MODEL_RESPONSE_INVALID` | yes | yes |
| `PROCESS_TIMEOUT` | yes | yes |
| `PROCESS_EXIT_NON_ZERO` | no | yes |
| `PROCESS_CANCELLED` | no | no |
| `PERMISSION_DENIED` | no | no |
| `TEST_FAILURE` | no | no |
| `REVIEW_REJECTED` | no | no |
| `HUMAN_APPROVAL_REQUIRED` | no | no |
| `BUDGET_EXCEEDED` | no | no |
| `PREMIUM_APPROVAL_REQUIRED` | no | no |

A legitimately failing test, a rejected review or a pending approval is never
retried on another model: the answer would not change.

## Secrets

Everything captured from a CLI passes through `redact_secrets` before it is
stored, logged or attached to an error: bearer tokens, vendor key formats, JWTs,
`*_KEY` / `*_TOKEN` / `*_SECRET` environment assignments, cookies and credential
file paths. Output is also size-bounded. No token is ever written to disk by
CodeConductor.
