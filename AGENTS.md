# AGENTS.md

Instructions for any AI agent working **on** this repository.

## Ground rules

- **Never invent a model identifier.** Only identifiers confirmed by the
  installed CLI belong in `config/providers.yaml`. When discovery is not
  possible, leave the allowlist empty — the router then skips that provider.
- **Never verify a flag from memory.** Run `--help` against the installed
  version before using any flag. Vendor CLIs change, and older syntax is a
  common source of silent failure.
- **Never add a paid API path.** No `OPENAI_API_KEY`, no `ANTHROPIC_API_KEY`, no
  Responses API, no vendor SDK for agent execution. Everything goes through the
  local CLI and the user's own session.
- **Never bypass approvals.** No `--dangerously-skip-permissions`,
  no `--dangerously-bypass-approvals-and-sandbox`, no `--force` / `--yolo`.
- **Never commit or push without being asked.** Push in particular requires
  explicit authorization every time.
- **Never store a credential** in the repository, in a fixture, or in a test.

## Style

The codebase is strict and consistent; match it rather than your defaults.

- `mypy` runs in **strict** mode. Everything is annotated.
- Domain models subclass `DomainModel`: frozen, `extra="forbid"`, whitespace
  stripped. Collections are tuples, not lists.
- Enums are `StrEnum` and `@unique`.
- Docstrings are one line, in English, and say *why* when the reason is not
  obvious. Models carry no docstring.
- Comments explain intent, not mechanics. Most code needs none.
- Line length 88; `ruff format` decides the rest.

## Before you finish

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

All four must pass. Do not commit with a failing gate.

## Tests

- The default suite must stay **offline**. Use the stand-in CLIs in
  `tests/conftest.py` (`fake_cli`, `fake_cli_sequence`) rather than a real
  provider.
- Anything that spends quota goes behind the `provider_smoke` or `e2e_real`
  marker.
- Prefer fixtures captured from real CLI output — several tests replay genuine
  Codex, Claude and Cursor envelopes, which is how the parsers stay honest.
- Test the invariant, not the current wording of a config file.

## Commits

Conventional commits, matching the existing history:

```
feat(providers): add Cursor, Claude Code and Codex CLI providers
fix(providers): omit codex options that resume does not accept
test(e2e): add the real end-to-end pipeline run
docs: document provider integration and cost control
```

Small, functional, auditable. One concern per commit. Branches are `feat/…`,
`fix/…` or `chore/…`, branched from the branch the work continues.

## Layering

`domain` knows nothing about any CLI. `providers` must not leak a vendor flag
into the domain — roles are expressed as permission profiles and each provider
translates them. If you find yourself importing `providers` from `domain`, the
design has drifted.
