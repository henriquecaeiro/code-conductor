import type { RunDetail, RunState, WorkflowStage } from "@/types/domain";
import { PIPELINE_STAGES, type GraphNodeState } from "@/features/session/types";

function stageIndex(stage: WorkflowStage): number {
  return PIPELINE_STAGES.indexOf(stage);
}

function stepForStage(runState: RunState | null | undefined, stage: WorkflowStage) {
  return runState?.steps.find((item) => item.stage === stage);
}

export function resolveGraphNodeState(
  stage: WorkflowStage,
  detail: RunDetail,
  runState?: RunState | null,
): GraphNodeState {
  const currentIndex = stageIndex(detail.current_stage);
  const stageIdx = stageIndex(stage);
  const step = stepForStage(runState, stage);

  if (detail.status === "cancelled") {
    if (stageIdx <= currentIndex) {
      return stageIdx < currentIndex ? "completed" : "cancelled";
    }

    return "pending";
  }

  if (detail.status === "failed" && stage === detail.current_stage) {
    return "failed";
  }

  if (
    detail.status === "waiting_approval" &&
    stage === detail.current_stage &&
    detail.pending_approval
  ) {
    return "waiting_approval";
  }

  if (step?.status === "completed") {
    return "completed";
  }

  if (step?.status === "failed") {
    return "failed";
  }

  if (step?.status === "cancelled") {
    return "cancelled";
  }

  if (stageIdx < currentIndex) {
    return "completed";
  }

  if (stageIdx === currentIndex) {
    if (detail.status === "completed") {
      return "completed";
    }

    if (detail.status === "running") {
      return "running";
    }

    if (detail.status === "waiting_approval") {
      return "waiting_approval";
    }

    return "running";
  }

  return "pending";
}

export function graphNodeLabel(state: GraphNodeState): string {
  switch (state) {
    case "pending":
      return "Aguardando";
    case "running":
      return "Em andamento";
    case "waiting_approval":
      return "Aguardando sua aprovação";
    case "completed":
      return "Concluída";
    case "failed":
      return "Falhou";
    case "cancelled":
      return "Cancelada";
    case "rejected":
      return "Retorno";
    default:
      return "";
  }
}

export function stageProgressState(
  stage: WorkflowStage,
  detail: RunDetail,
  runState?: RunState | null,
): "complete" | "pending" | "active_indeterminate" | "waiting_approval" | "failed" {
  const nodeState = resolveGraphNodeState(stage, detail, runState);

  if (nodeState === "completed") {
    return "complete";
  }

  if (nodeState === "failed") {
    return "failed";
  }

  if (nodeState === "waiting_approval") {
    return "waiting_approval";
  }

  if (nodeState === "running" || nodeState === "rejected") {
    return "active_indeterminate";
  }

  return "pending";
}
