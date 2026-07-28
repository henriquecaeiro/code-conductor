# Development

## Setup

```bash
python -m venv .venv
```

```bash
.venv/Scripts/python.exe -m pip install -e ".[dev]"
```

```bash
.venv/Scripts/python.exe -m code_conductor doctor
```

`doctor` reports which CLIs are installed, signed in and usable. It spends no
model quota.

## Gates

All four must pass before a commit.

```bash
.venv/Scripts/ruff.exe check .
```

```bash
.venv/Scripts/ruff.exe format --check .
```

```bash
.venv/Scripts/mypy.exe src tests
```

```bash
.venv/Scripts/python.exe -m pytest -q
```

`mypy` runs strict. `.gitattributes` normalizes line endings to LF so the
formatter behaves identically on every platform.

## Commit convention

Conventional commits, matching the existing history:

```
feat(persistence): add workflow repositories and migrations
fix(providers): omit codex options that resume does not accept
test(api): cover run lifecycle and approval endpoints
docs: document API, SSE and persistence
chore: restore strict typing and formatting gates
```

Small, functional, auditable — one concern per commit. Branches are `feat/…`,
`fix/…` or `chore/…`, branched from the branch the work continues. Never commit
with a red gate.

## Layering

```
domain      contracts and invariants — imports nothing from the layers below
providers   runs agents on local CLIs, normalizes what comes back
routing     chooses provider and model, tracks consumption
git         isolated worktrees, commit and push gates
persistence SQLAlchemy tables and repositories
application orchestrator, planner, events, artifacts
api         HTTP and SSE
```

Dependencies point inward. `domain` must never import `providers`, FastAPI or
SQLAlchemy — if you find yourself needing to, the design has drifted.

## Adding a provider

1. Run `--help` against the installed CLI. **Never** take a flag from memory or
   from an older version; that is the most common source of silent failure.
2. Subclass `CliAgentProvider` in `providers/`. Implement `version_arguments`,
   `authentication_arguments`, `parse_authentication`, `build_invocation`,
   `parse_execution` and `capabilities`.
3. Deliver the prompt on **stdin**, so no shell quoting can corrupt it.
4. Translate the role's `PermissionProfile` into the CLI's own flags. Write
   access is for the Implementer only; commit and push are denied to everyone.
5. Register it in `providers/factory.py` and add it to `config/providers.yaml`
   with `allowed_models: []` until discovery confirms identifiers.
6. Add offline tests using `fake_cli` from `tests/conftest.py`, replaying output
   you captured from the real CLI.
7. Add it to `tests/test_provider_smoke.py`.

## Adding an event

1. Add the member to `WorkflowEventType` in `domain/enums.py`.
2. Update `tests/test_domain_enums.py` — the value list is asserted, so a new
   event cannot slip in unnoticed.
3. Publish it through `EventPublisher`, never by writing a row directly: the
   publisher persists and broadcasts in the right order.
4. If it is terminal, add it to `TERMINAL_EVENT_TYPES` so the stream closes.
5. Document it in `docs/sse.md`.

Events carry conclusions. Never publish raw model reasoning.

## Adding a migration

See [persistence.md](persistence.md#adding-a-migration).

## Running the E2E safely

The real end-to-end tests and the proof of life **never touch this repository**.
They create a throwaway Git repository in a temporary directory, work only
inside a worktree of it, and remove it afterwards.

```bash
.venv/Scripts/python.exe -m pytest -m e2e_real -s
```

```bash
.venv/Scripts/python.exe -m code_conductor proof-of-life
```

```bash
.venv/Scripts/python.exe -m code_conductor proof-of-life --mock
```

`--mock` exercises the whole pipeline offline. It reports the commit-dependent
checks as SKIPPED rather than claiming them, because the deterministic provider
does not modify files.

Add `--keep` to leave the temporary workspace for inspection.

## Cost discipline

- The default suite is offline and must stay that way. Use the stand-in CLIs in
  `tests/conftest.py`.
- Anything that spends quota goes behind the `provider_smoke` or `e2e_real`
  marker, which `pyproject.toml` deselects by default.
- Prefer deterministic tools over models: lint, type checking and tests answer
  their own questions.
