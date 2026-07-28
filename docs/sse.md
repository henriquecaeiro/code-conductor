# Events and streaming

A run publishes what it is doing as it happens. Events are **persisted first and
broadcast second**, so a subscriber never sees an event for a transition that
was rolled back, and a subscriber that connects late replays everything from
storage.

## Vocabulary

| Event | Meaning |
|---|---|
| `run_created` | The request was recorded |
| `run_started` | The first step began |
| `step_started` | An agent step began |
| `step_completed` | An agent step finished |
| `provider_selected` | The router chose a provider, with its reason |
| `model_selected` | The router chose a model and tier |
| `provider_process_started` | A CLI process launched |
| `provider_output_received` | The CLI returned |
| `agent_response_validated` | The reply satisfied its contract |
| `command_started` / `command_finished` | A command ran |
| `test_started` / `test_finished` | A test run |
| `artifact_created` | An artifact was stored |
| `review_approved` / `review_rejected` | The reviewer's verdict |
| `approval_required` | A gate opened |
| `approval_approved` / `approval_rejected` | A human decided |
| `run_paused` / `run_resumed` | The run stopped or continued |
| `run_escalated` | The attempt limit or a budget forced a human decision |
| `run_cancelled` / `run_failed` / `run_completed` | Terminal |

`run_completed`, `run_failed` and `run_cancelled` are terminal: the stream sends
them and closes.

## What is never streamed

Events carry conclusions only — a summary, a command, a result, an artifact id,
a short justification. They never carry raw model reasoning, and never carry
secrets: everything captured from a CLI passes through redaction before it is
stored, and a test asserts messages stay within their length bound.

## Reading persisted events

```bash
curl -s http://127.0.0.1:8000/api/v1/runs/$RUN_ID/events
```

```bash
curl -s "http://127.0.0.1:8000/api/v1/runs/$RUN_ID/events?after=12&limit=50"
```

`sequence` is assigned by the database, not by the producer, so ordering has a
single source of truth.

## Streaming

```bash
curl -N http://127.0.0.1:8000/api/v1/runs/$RUN_ID/events/stream
```

```
id: 7
event: provider_selected
data: {"sequence":7,"event_type":"provider_selected","message":"Selected provider codex.","stage":"implementation","data":{"provider":"codex","reason":"role implementer defaults to tier balanced"},"artifact_ids":[]}

id: 8
event: model_selected
data: {"sequence":8,"event_type":"model_selected","message":"Selected model gpt-5.5 (balanced).","stage":"implementation","data":{"model":"gpt-5.5","tier":"balanced"},"artifact_ids":[]}

: heartbeat
```

The `id:` field is the sequence number. `: heartbeat` is a comment frame sent
every 15 seconds so an idle connection is not closed by a proxy.

## Reconnecting

Reconnect with the last id you saw and nothing is lost:

```bash
curl -N -H 'Last-Event-ID: 8' http://127.0.0.1:8000/api/v1/runs/$RUN_ID/events/stream
```

```bash
curl -N "http://127.0.0.1:8000/api/v1/runs/$RUN_ID/events/stream?after=8"
```

The stream replays everything after that sequence from storage, then follows
live events. A browser's `EventSource` sends `Last-Event-ID` automatically.

The subscription is opened **before** the replay starts, so an event produced
during the replay is buffered rather than lost in the gap between the two. Live
events whose sequence was already replayed are dropped rather than duplicated.

## Why an in-process broker

The database is the durable log; the broker is only fan-out to connected
clients. A subscriber that misses a broadcast recovers by replaying from a
sequence number, so no message queue is needed for a single process that owns
its runs. A slow consumer is never allowed to stall the run producing the
events.
