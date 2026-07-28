# CodeConductor

**A multi-agent orchestrator for software engineering — with a human on every
irreversible step, and no paid API required.**

CodeConductor turns an informal bug report into a specification, an
investigation, an implementation inside an isolated Git worktree, and an
independent review by a *different* AI provider. It stops and asks a human four
times. Commit and push are separate authorizations. Silence is never approval.

Agents run on CLIs already installed and signed in on the machine — Codex
(ChatGPT plan) and Cursor. No `OPENAI_API_KEY`, no `ANTHROPIC_API_KEY`, no
`CURSOR_API_KEY`, and no credentials stored anywhere in the project.

---

## The problem

Letting an AI agent loose on a repository has three failure modes that matter:

1. **It edits your working tree.** A half-finished attempt leaves you cleaning up.
2. **It reviews its own work.** The same model that wrote the bug approves the
   fix, because it shares the reasoning that produced it.
3. **It commits.** By the time you look, history already moved.

CodeConductor answers each one structurally: writes happen only in a dedicated
worktree, review runs on a different provider, and Git operations belong to the
human, not the agent.

## Features

- **Deterministic orchestration.** The state machine is a pure function. No
  model is ever asked what to do next.
- **Independent review.** The router removes the implementer's provider from the
  reviewer's candidates.
- **Isolated implementation.** Every write is confined to a Git worktree; the
  main checkout keeps its branch and stays clean.
- **Four human gates**, with commit and push as separate decisions.
- **Resumable.** Each transition commits on its own, so a run survives a restart
  and a gate can stay open for days.
- **Live and replayable events** over SSE, resumable with `Last-Event-ID`.
- **No invented model ids.** Only identifiers the installed CLI confirmed.
- **Budgeted.** Calls, retries and premium escalations are capped per run.
- **Redacted.** Everything captured from a CLI is scrubbed before it is stored.

## Architecture

```mermaid
flowchart TB
    Client["Client (curl, browser)"] --> API["API — FastAPI + SSE"]
    API --> App["Application — orchestrator, planner, events, artifacts"]
    App --> Routing["Routing — model router, budget ledger"]
    App --> Providers["Providers — Codex, Cursor, Claude, Mock"]
    App --> Git["Git — worktrees, commit and push gates"]
    App --> Store["Persistence — SQLAlchemy + Alembic"]
    Routing --> Domain["Domain — contracts and invariants"]
    Providers --> Domain
    Git --> Domain
    Store --> Domain
    Providers --> CLIs["Local CLIs (already signed in)"]
```

Dependencies point inward. `domain` imports no CLI, no FastAPI and no
SQLAlchemy; rows are translated to contracts by an explicit mapping.

## The flow

```mermaid
flowchart TD
    Start([Request]) --> PO[Product Owner]
    PO --> G1{{Approve specification}}
    G1 -->|rejected| G1
    G1 -->|approved| INV[Investigator]
    INV --> G2{{Approve plan}}
    G2 -->|approved| IMPL[Implementer — isolated worktree]
    IMPL --> REV[Reviewer — different provider]
    REV -->|rejected| Retry{Attempts left?}
    Retry -->|yes| IMPL
    Retry -->|no| Esc([Escalated to a human])
    REV -->|approved| G3{{Approve implementation}}
    G3 --> G4{{Authorize commit}}
    G4 --> Commit[CodeConductor commits]
    Commit --> Sum[Final summary]
    Sum --> Done([Completed])
    Done -.->|separate authorization| Push([Push])
```

## The agents

| Role | Reads | Runs tests | Writes | Commits |
|---|---|---|---|---|
| **Product Owner** — turns the request into a testable specification | yes | no | no | never |
| **Investigator** — finds the root cause with evidence, proposes a plan | yes | yes | no | never |
| **Implementer** — implements the approved scope, updates tests | yes | yes | worktree only | never |
| **Reviewer** — checks the diff against the criteria, reports findings | yes | yes | no | never |

The Reviewer receives the specification, the investigation, the diff and the
test results — never the Implementer's raw conversation.

## Providers

| Provider | Command | Authentication | Default |
|---|---|---|---|
| `mock` | — | none | offline development |
| `codex` | `codex` | ChatGPT plan (`codex login`) | Implementer |
| `cursor` | `cursor-agent` | Cursor account (`cursor-agent login`) | Product Owner, Reviewer |
| `claude` | `claude` | Claude subscription (`claude auth login`) | optional, disabled |

None is mandatory. CodeConductor runs with only the mock, with a single CLI, or
with any combination. See [docs/providers.md](docs/providers.md).

## Security

- No agent can commit or push. CodeConductor performs both, and only with a
  validated approval record.
- Commit and push are **separate** authorizations. Approving one never grants
  the other.
- Write access is granted to the Implementer alone, and only inside its worktree.
- Destructive git verbs are refused, including when hidden behind a global
  option that consumes its value (`git -c key=value reset`).
- `--dangerously-skip-permissions`, `--dangerously-bypass-approvals-and-sandbox`,
  `--force` and `--yolo` are never passed.
- Every byte captured from a CLI passes through redaction before being stored.
- No credential is written to the repository, and `.env.example` contains none.

See [docs/approvals.md](docs/approvals.md) and
[docs/git-worktrees.md](docs/git-worktrees.md).

## Requirements

- Windows 11, macOS or Linux
- Python 3.12
- Git 2.40+
- Optionally: Codex CLI, Cursor Agent CLI, Claude Code CLI

## Install (Windows)

```bash
python -m venv .venv
```

```bash
.venv/Scripts/python.exe -m pip install -e ".[dev]"
```

```bash
.venv/Scripts/python.exe -m code_conductor migrate
```

```bash
.venv/Scripts/python.exe -m code_conductor doctor
```

`doctor` reports what this machine can actually do, and spends no quota:

```
codex    ready          codex-cli 0.145.0
cursor   ready          2026.07.23-e383d2b
claude   disabled

2 providers ready: implementation and review can differ.
```

## Configuration

`config/providers.yaml`, `config/models.yaml`, `config/model_capabilities.yaml`,
`config/routing.yaml` and `config/budgets.yaml`. Environment overrides (no
credentials):

```

Each run defaults to automatic routing. Clients may instead submit a custom,
immutable profile for Product Owner, Investigation, Implementation, Review and
Final Summary. A custom profile pins the exact provider, model and confirmed
reasoning effort; it never silently falls back. The Reviewer must use a
different provider from the Implementer. If omitted, Final Summary inherits the
Product Owner profile. See [docs/configuration.md](docs/configuration.md).
CODE_CONDUCTOR_DATABASE_URL       CODE_CONDUCTOR_ARTIFACTS_DIR
CODE_CONDUCTOR_CODEX_ENABLED      CODE_CONDUCTOR_CODEX_COMMAND
CODE_CONDUCTOR_CURSOR_ENABLED     CODE_CONDUCTOR_CURSOR_COMMAND
CODE_CONDUCTOR_CLAUDE_ENABLED     CODE_CONDUCTOR_CLAUDE_COMMAND
CODE_CONDUCTOR_MAX_PREMIUM_CALLS  CODE_CONDUCTOR_CONFIG_DIR
```

## Run it

```bash
.venv/Scripts/python.exe -m code_conductor serve
```

Interactive docs at `http://127.0.0.1:8000/docs`.

### Create a run

```bash
curl -sX POST http://127.0.0.1:8000/api/v1/runs -H 'Content-Type: application/json' -d '{"user_request":"add() subtracts instead of adding; fix it without changing the test","repository_path":"C:/DEV/my-project"}'
```

### Watch it

```bash
curl -N http://127.0.0.1:8000/api/v1/runs/$RUN_ID/events/stream
```

```
id: 7
event: provider_selected
data: {"sequence":7,"event_type":"provider_selected","message":"Selected provider codex.","stage":"implementation","data":{"provider":"codex","reason":"role implementer defaults to tier balanced"}}
```

### Approve a stage

```bash
curl -s http://127.0.0.1:8000/api/v1/runs/$RUN_ID | python -c "import json,sys;print(json.load(sys.stdin)['pending_approval'])"
```

```bash
curl -sX POST http://127.0.0.1:8000/api/v1/approvals/$APPROVAL_ID/approve -H 'Content-Type: application/json' -d '{"decided_by":"henrique"}'
```

### Inspect

```bash
curl -s http://127.0.0.1:8000/api/v1/runs/$RUN_ID/state
```

```bash
curl -s http://127.0.0.1:8000/api/v1/runs/$RUN_ID/usage
```

Full reference: [docs/api.md](docs/api.md), [docs/sse.md](docs/sse.md).

## Proof of life

One command drives everything against a throwaway repository containing a real
bug — never this one.

```bash
.venv/Scripts/python.exe -m code_conductor proof-of-life
```

```bash
.venv/Scripts/python.exe -m code_conductor proof-of-life --mock
```

It requires the fixture test to fail first, lets the agents fix it, runs the
test itself rather than trusting the report, proves the commit is refused
without approval and succeeds with it, proves the push stays refused, and checks
the run survives a restart. See
[docs/proof-of-life.md](docs/proof-of-life.md).

## Tests

```bash
.venv/Scripts/python.exe -m pytest -q
```

The default suite is **fully offline** and never spends quota. Provider
behaviour is exercised against stand-in CLIs that replay output captured from
the real ones.

```bash
.venv/Scripts/python.exe -m pytest -m provider_smoke -s
```

```bash
.venv/Scripts/python.exe -m pytest -m e2e_real -s
```

Both are opt-in. See [docs/testing.md](docs/testing.md).

### Frontend

```bash
cd frontend
npm ci
npm run dev
```

With the API running (`python -m code_conductor serve`), the Vite dev server proxies
`/api`, `/health` and `/ready`. See [frontend/README.md](frontend/README.md) and
[docs/frontend-architecture.md](docs/frontend-architecture.md).

## Layout

```
config/           provider, model, routing and budget YAML
docs/             architecture, providers, API, SSE, persistence, testing
frontend/         React SPA (Vite + TypeScript + MUI)
migrations/       Alembic revisions
src/code_conductor/
  api/            FastAPI routes, schemas, SSE
  application/    orchestrator, planner, events, artifacts
  config/         YAML loading and validation
  domain/         contracts and invariants
  git/            worktrees, commit and push gates
  persistence/    SQLAlchemy models, mapping, repositories
  providers/      Codex, Cursor, Claude Code, mock
  routing/        model router and budget ledger
tests/            offline suite plus opt-in real suites
```

## Architectural decisions

- **The orchestrator is not a model.** Transitions are a pure function of state.
  A model deciding control flow would be slower, costlier and unreproducible.
- **The reviewer must differ from the implementer.** Correlated errors are the
  main failure mode of self-review.
- **Model ids are discovered, never invented.** A provider with no confirmed
  identifier is simply never selected.
- **Storage owns event ordering.** `sequence` comes from the database, giving
  the stream one source of truth to resume from.
- **The domain never imports infrastructure.** Rows are mapped explicitly, so a
  column rename cannot reshape a contract.
- **Verification belongs to CodeConductor.** The agent reports which tests it
  ran; CodeConductor runs them and believes the exit code.

## Limitations and roadmap

See [IMPLEMENTATION_PROGRESS.md](IMPLEMENTATION_PROGRESS.md) — including the
bugs that only surfaced by running against real CLIs.

## Contributing

Read [AGENTS.md](AGENTS.md) and [docs/development.md](docs/development.md).
Conventional commits; all four gates green before committing.

## License

MIT — see [LICENSE](LICENSE).

## Status

MVP complete and demonstrable: persistence, API, SSE, approvals, worktrees,
cancellation, resume and a reproducible proof of life against real providers.
