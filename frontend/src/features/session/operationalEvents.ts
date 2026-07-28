import type { EventView, WorkflowStage } from "@/types/domain";

const OPERATIONAL_TYPES = new Set([
  "step_started",
  "provider_selected",
  "model_selected",
  "provider_process_started",
  "provider_output_received",
  "agent_response_validated",
  "command_started",
  "command_finished",
  "test_started",
  "test_finished",
  "artifact_created",
]);

export function isOperationalEvent(event: EventView): boolean {
  return OPERATIONAL_TYPES.has(event.event_type);
}

export function groupOperationalEventsByStage(
  events: EventView[],
): Map<WorkflowStage, EventView[]> {
  const map = new Map<WorkflowStage, EventView[]>();

  for (const event of events) {
    if (!isOperationalEvent(event)) {
      continue;
    }

    const stage = event.stage;

    if (!stage) {
      continue;
    }

    const bucket = map.get(stage) ?? [];
    bucket.push(event);
    map.set(stage, bucket);
  }

  return map;
}

export function summarizeOperationalEvents(events: EventView[]): string[] {
  const lines: string[] = [];
  let commands = 0;
  let tests = 0;
  let artifacts = 0;

  for (const event of events) {
    if (
      event.event_type === "command_started" ||
      event.event_type === "command_finished"
    ) {
      commands += 1;
    }

    if (event.event_type === "test_started" || event.event_type === "test_finished") {
      tests += 1;
    }

    if (event.event_type === "artifact_created") {
      artifacts += 1;
    }
  }

  if (commands > 0) {
    lines.push(`${commands} evento(s) de comando`);
  }

  if (tests > 0) {
    lines.push(`${tests} evento(s) de teste`);
  }

  if (artifacts > 0) {
    lines.push(`${artifacts} artefato(s) criado(s)`);
  }

  const providers = events.filter((e) => e.event_type === "provider_selected");
  const models = events.filter((e) => e.event_type === "model_selected");

  if (providers.length > 0) {
    const last = providers[providers.length - 1];
    const provider = (last.data as { provider?: string }).provider ?? last.message;
    lines.push(`Provider: ${provider}`);
  }

  if (models.length > 0) {
    const last = models[models.length - 1];
    const model = (last.data as { model?: string }).model ?? last.message;
    lines.push(`Modelo: ${model}`);
  }

  return lines;
}
