import type {
  ApprovalView,
  EventView,
  InvestigationReport,
  ImplementationReport,
  ReviewReport,
  RunDetail,
  RunState,
  TaskSpecification,
  WorkflowStage,
} from "@/types/domain";
import { groupOperationalEventsByStage } from "@/features/session/operationalEvents";
import {
  PIPELINE_STAGES,
  type ConversationMessage,
  type StepMeta,
} from "@/features/session/types";

function stepMetaForStage(
  runState: RunState | null | undefined,
  stage: WorkflowStage,
): StepMeta | undefined {
  if (!runState) {
    return undefined;
  }

  const step = runState.steps.find((item) => item.stage === stage);

  if (!step) {
    return undefined;
  }

  return {
    provider: step.provider,
    model: step.model,
    tier: step.tier,
    durationMs: step.duration_ms,
    status: step.status,
  };
}

function findStageTimestamp(
  events: EventView[],
  stage: WorkflowStage,
  type: string,
): string | undefined {
  const match = events.find(
    (event) => event.stage === stage && event.event_type === type,
  );

  return match?.occurred_at;
}

function decidedApprovals(approvals: ApprovalView[]): ApprovalView[] {
  return [...approvals]
    .filter((item) => item.status === "approved" || item.status === "rejected")
    .sort((a, b) => {
      const aTime = a.decided_at ?? a.requested_at;
      const bTime = b.decided_at ?? b.requested_at;

      return aTime.localeCompare(bTime);
    });
}

function pendingApprovalMessage(approval: ApprovalView): ConversationMessage {
  return {
    id: `approval-pending-${approval.approval_id}`,
    anchorId: `approval-${approval.approval_id}`,
    kind: "approval_pending",
    stage: approval.stage,
    timestamp: approval.requested_at,
    approval,
  };
}

function decidedApprovalMessage(approval: ApprovalView): ConversationMessage {
  return {
    id: `approval-${approval.status}-${approval.approval_id}`,
    anchorId: `approval-${approval.approval_id}`,
    kind: approval.status === "approved" ? "approval_approved" : "approval_rejected",
    stage: approval.stage,
    timestamp: approval.decided_at ?? approval.requested_at,
    approval,
  };
}

function operationalForStage(
  stage: WorkflowStage,
  operationalByStage: Map<WorkflowStage, EventView[]>,
): EventView[] | undefined {
  const events = operationalByStage.get(stage);

  if (!events || events.length === 0) {
    return undefined;
  }

  return events;
}

export function buildConversation({
  detail,
  approvals,
  events,
  runState,
}: {
  detail: RunDetail;
  approvals: ApprovalView[];
  events: EventView[];
  runState?: RunState | null;
}): ConversationMessage[] {
  const messages: ConversationMessage[] = [];
  const operationalByStage = groupOperationalEventsByStage(events);
  const decided = decidedApprovals(approvals);
  const pendingIds = new Set(
    approvals
      .filter((item) => item.status === "pending")
      .map((item) => item.approval_id),
  );

  const createdEvent = events.find((event) => event.event_type === "run_created");

  messages.push({
    id: "user-request",
    anchorId: "message-user-request",
    kind: "user_request",
    content: detail.user_request,
    timestamp: createdEvent?.occurred_at ?? detail.created_at,
  });

  const spec = detail.task_specification as TaskSpecification | null;

  if (spec) {
    messages.push({
      id: "task-specification",
      anchorId: "message-task-specification",
      kind: "task_specification",
      stage: "product_owner",
      timestamp: findStageTimestamp(events, "product_owner", "step_completed"),
      specification: spec,
      stepMeta: stepMetaForStage(runState, "product_owner"),
      operationalEvents: operationalForStage("product_owner", operationalByStage)
        ? { events: operationalForStage("product_owner", operationalByStage)! }
        : undefined,
    });
  } else if (
    detail.current_stage === "product_owner" &&
    detail.status === "running" &&
    !spec
  ) {
    messages.push({
      id: "progress-product-owner",
      anchorId: "message-progress-product-owner",
      kind: "progress",
      stage: "product_owner",
      agentRole: "product_owner",
      message: "Product Owner está elaborando a especificação…",
    });
  }

  for (const approval of decided.filter((item) => item.stage === "product_owner")) {
    messages.push(decidedApprovalMessage(approval));
  }

  if (
    detail.pending_approval?.stage === "product_owner" &&
    pendingIds.has(detail.pending_approval.approval_id)
  ) {
    const pending = approvals.find(
      (item) => item.approval_id === detail.pending_approval?.approval_id,
    );

    if (pending) {
      messages.push(pendingApprovalMessage(pending));
    }
  }

  const investigation = detail.investigation_report as InvestigationReport | null;

  if (investigation) {
    messages.push({
      id: "investigation-report",
      anchorId: "message-investigation-report",
      kind: "investigation_report",
      stage: "investigation",
      timestamp: findStageTimestamp(events, "investigation", "step_completed"),
      report: investigation,
      stepMeta: stepMetaForStage(runState, "investigation"),
      operationalEvents: operationalForStage("investigation", operationalByStage)
        ? { events: operationalForStage("investigation", operationalByStage)! }
        : undefined,
    });
  } else if (detail.current_stage === "investigation" && detail.status === "running") {
    messages.push({
      id: "progress-investigation",
      anchorId: "message-progress-investigation",
      kind: "progress",
      stage: "investigation",
      agentRole: "investigator",
      message: "Investigador está analisando o problema…",
    });
  }

  for (const approval of decided.filter((item) => item.stage === "investigation")) {
    messages.push(decidedApprovalMessage(approval));
  }

  if (
    detail.pending_approval?.stage === "investigation" &&
    pendingIds.has(detail.pending_approval.approval_id)
  ) {
    const pending = approvals.find(
      (item) => item.approval_id === detail.pending_approval?.approval_id,
    );

    if (pending) {
      messages.push(pendingApprovalMessage(pending));
    }
  }

  const implementation = detail.implementation_report as ImplementationReport | null;

  if (implementation) {
    messages.push({
      id: `implementation-report-${implementation.attempt}`,
      anchorId: "message-implementation-report",
      kind: "implementation_report",
      stage: "implementation",
      timestamp: findStageTimestamp(events, "implementation", "step_completed"),
      report: implementation,
      stepMeta: stepMetaForStage(runState, "implementation"),
      operationalEvents: operationalForStage("implementation", operationalByStage)
        ? { events: operationalForStage("implementation", operationalByStage)! }
        : undefined,
    });
  } else if (detail.current_stage === "implementation" && detail.status === "running") {
    messages.push({
      id: "progress-implementation",
      anchorId: "message-progress-implementation",
      kind: "progress",
      stage: "implementation",
      agentRole: "implementer",
      message: "Implementador está aplicando alterações…",
    });
  }

  const review = detail.review_report as ReviewReport | null;

  if (review) {
    messages.push({
      id: `review-report-${review.implementation_attempt}`,
      anchorId: "message-review-report",
      kind: "review_report",
      stage: "review",
      timestamp: findStageTimestamp(events, "review", "step_completed"),
      report: review,
      stepMeta: stepMetaForStage(runState, "review"),
      operationalEvents: operationalForStage("review", operationalByStage)
        ? { events: operationalForStage("review", operationalByStage)! }
        : undefined,
    });
  } else if (detail.current_stage === "review" && detail.status === "running") {
    messages.push({
      id: "progress-review",
      anchorId: "message-progress-review",
      kind: "progress",
      stage: "review",
      agentRole: "reviewer",
      message: "Revisor está avaliando a implementação…",
    });
  }

  for (const approval of decided.filter((item) => item.stage === "review")) {
    messages.push(decidedApprovalMessage(approval));
  }

  if (
    detail.pending_approval?.stage === "review" &&
    pendingIds.has(detail.pending_approval.approval_id)
  ) {
    const pending = approvals.find(
      (item) => item.approval_id === detail.pending_approval?.approval_id,
    );

    if (pending) {
      messages.push(pendingApprovalMessage(pending));
    }
  }

  for (const approval of decided.filter(
    (item) =>
      item.approval_type === "commit" ||
      item.approval_type === "push" ||
      item.stage === "final_summary",
  )) {
    messages.push(decidedApprovalMessage(approval));
  }

  if (detail.pending_approval && pendingIds.has(detail.pending_approval.approval_id)) {
    const stage = detail.pending_approval.stage;
    const alreadyAdded = messages.some(
      (message) =>
        message.kind === "approval_pending" &&
        message.kind === "approval_pending" &&
        "approval" in message &&
        message.approval.approval_id === detail.pending_approval?.approval_id,
    );

    if (
      !alreadyAdded &&
      stage !== "product_owner" &&
      stage !== "investigation" &&
      stage !== "review"
    ) {
      const pending = approvals.find(
        (item) => item.approval_id === detail.pending_approval?.approval_id,
      );

      if (pending) {
        messages.push(pendingApprovalMessage(pending));
      }
    }
  }

  const finalSummary = detail.final_summary as Record<string, unknown> | null;

  if (finalSummary) {
    messages.push({
      id: "final-summary",
      anchorId: "message-final-summary",
      kind: "final_summary",
      stage: "final_summary",
      timestamp: events.find((event) => event.event_type === "run_completed")
        ?.occurred_at,
      summary: finalSummary,
    });
  }

  if (detail.status === "failed" && detail.last_error) {
    messages.push({
      id: "run-failed",
      anchorId: "message-run-failed",
      kind: "run_failed",
      stage: detail.current_stage,
      timestamp: events.find((event) => event.event_type === "run_failed")?.occurred_at,
      error: detail.last_error,
    });
  }

  if (detail.status === "cancelled") {
    const cancelEvent = events.find((event) => event.event_type === "run_cancelled");

    messages.push({
      id: "run-cancelled",
      anchorId: "message-run-cancelled",
      kind: "run_cancelled",
      timestamp: cancelEvent?.occurred_at,
      reason: cancelEvent?.message,
    });
  }

  if (detail.escalation_reason) {
    messages.push({
      id: "escalation",
      anchorId: "message-escalation",
      kind: "system",
      content: detail.escalation_reason,
      stage: detail.current_stage,
    });
  }

  return messages;
}

export function anchorIdForStage(stage: WorkflowStage): string {
  switch (stage) {
    case "product_owner":
      return "message-task-specification";
    case "investigation":
      return "message-investigation-report";
    case "implementation":
      return "message-implementation-report";
    case "review":
      return "message-review-report";
    case "final_summary":
      return "message-final-summary";
    default:
      return `message-stage-${stage}`;
  }
}

export { PIPELINE_STAGES };
