# Persistence

A run outlives the process that started it. Every transition commits on its own,
so CodeConductor can be stopped between any two steps and pick up where it left
off — which is what makes the approval gates usable at human speed. A gate can
stay open for days.

## Stack

- **SQLAlchemy 2.0** with the async engine
- **Alembic** for migrations
- **SQLite** by default (`aiosqlite`), PostgreSQL possible without code changes

```
CODE_CONDUCTOR_DATABASE_URL=sqlite+aiosqlite:///./code-conductor.db
```

Migrations run against the blocking driver — Alembic's DDL is synchronous — and
`sync_database_url` derives it from the same setting, so the two can never point
at different databases.

## Tables

| Table | Holds |
|---|---|
| `workflows` | The run: status, stage, attempt, reports, Git coordinates |
| `workflow_steps` | One row per agent execution, with provider, model, tier and routing reason |
| `workflow_events` | Append-only log; `sequence` is the SSE resume cursor |
| `artifacts` | Metadata, hash and size; content lives on disk |
| `approvals` | Every gate, its request and its decision |
| `provider_sessions` | Provider session ids, for a safe resume |
| `provider_usage` | Tokens, duration and any reported cost, per step |

## The domain never sees SQLAlchemy

`domain` imports no ORM, no FastAPI and no driver. Rows are translated by an
explicit mapping in `persistence/mapping.py`. Nothing is shared between a row
and a contract, so renaming a column cannot silently reshape a domain model, and
a frozen validated contract is never handed out as a mutable row.

## The aggregate spans tables

`WorkflowState` is assembled from several tables on read: the run row, its
pending gate, its decided gates, its artifacts and its last event sequence. A
run paused at a gate is only valid *while it still carries that gate*, so the
gate has to come back with it.

Reads reconcile three situations the schema alone cannot prevent:

- a gate decided while the process was down leaves the row marked "waiting" with
  nothing to wait for → the run comes back **running**;
- a finished run that still has an open gate → the gate is **dropped**, because
  nobody will ever decide it;
- a gate opened just before a crash → the run comes back **waiting**.

Writes are the mirror image: `create` and `save` persist the row and echo back
the aggregate they were given. Only reads assemble, because a write happens
before the sibling rows exist.

## Migrations

```bash
python -m code_conductor migrate
```

```bash
python -m alembic upgrade head
```

```bash
python -m alembic downgrade base
```

Verified on an empty database, on an already-initialised one (idempotent), and
in reverse. `render_as_batch` is enabled because SQLite cannot `ALTER` most
columns in place; batch mode rewrites the table instead, which keeps future
migrations portable to PostgreSQL.

Starting the API also creates the schema if it is missing, so a fresh checkout
is usable without running Alembic first. Migrations remain the mechanism for
*evolving* an existing database.

### Adding a migration

1. Change the models in `persistence/models.py`.
2. `python -m alembic revision --autogenerate -m "what changed"`
3. Read the generated file — autogenerate is a draft, not an answer.
4. Apply it, then apply it again, then downgrade it.
5. Add or extend a round-trip test in `tests/test_persistence.py`.

## Artifacts

Content is written to `CODE_CONDUCTOR_ARTIFACTS_DIR` (default `./artifacts`) and
the row keeps the hash, size and content type. Keeping bytes out of the database
makes diffs and command output cheap to store and stream, while the hash keeps
an artifact verifiable.

The artifact id is derived from the content digest, so re-running a step that
produces the same diff does not pile up duplicates.

Everything written passes through secret redaction first — artifacts are the one
place raw provider output would otherwise be persisted verbatim.

## Restart behaviour

```bash
curl -sX POST .../runs -d '{"user_request":"..."}'   # run stops at a gate
```

Stop the process. Start it again. `GET /api/v1/runs/{id}` returns the same run,
the same reports, the same open gate and the same event history. Approving then
continues it.

`tests/test_persistence.py` and `tests/test_api.py` both assert this, and the
proof of life demonstrates it against a brand new application object over the
same database file.
