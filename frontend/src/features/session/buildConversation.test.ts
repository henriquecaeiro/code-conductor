import { describe, expect, it } from "vitest";
import { buildConversation } from "@/features/session/buildConversation";
import { runDetail, approval, events } from "@/test/fixtures";

describe("buildConversation", () => {
  it("maps user request and specification to conversation messages", () => {
    const messages = buildConversation({
      detail: runDetail,
      approvals: [approval],
      events,
      runState: null,
    });

    expect(messages[0]?.kind).toBe("user_request");
    expect(messages.some((m) => m.kind === "task_specification")).toBe(true);
    expect(messages.some((m) => m.kind === "approval_pending")).toBe(true);
  });

  it("includes investigation and implementation reports when present", () => {
    const messages = buildConversation({
      detail: {
        ...runDetail,
        status: "completed",
        pending_approval: null,
        investigation_report: {
          summary: "Resumo investigação",
          root_cause: "Bug no operador",
          reproduction_steps: [],
          evidence: [],
          hypotheses: [],
          implementation_plan: [],
          recommended_tests: [],
        },
        implementation_report: {
          summary: "Implementado",
          attempt: 1,
          changed_files: [],
          commands: [],
          tests: [],
          diff_artifact_id: "diff-1",
          notes: [],
        },
        review_report: {
          summary: "Revisão ok",
          implementation_attempt: 1,
          verdict: "approved",
          reviewed_diff_artifact_id: "diff-1",
          acceptance_criteria: [],
          findings: [],
          commands: [],
          tests: [],
          notes: [],
        },
        final_summary: { summary: "Concluído com sucesso" },
      },
      approvals: [],
      events,
      runState: null,
    });

    expect(messages.some((m) => m.kind === "investigation_report")).toBe(true);
    expect(messages.some((m) => m.kind === "implementation_report")).toBe(true);
    expect(messages.some((m) => m.kind === "review_report")).toBe(true);
    expect(messages.some((m) => m.kind === "final_summary")).toBe(true);
  });

  it("builds failure and cancellation messages", () => {
    const failed = buildConversation({
      detail: { ...runDetail, status: "failed", last_error: "Erro crítico" },
      approvals: [],
      events: [{ ...events[0], event_type: "run_failed", message: "Falhou" }],
      runState: null,
    });

    expect(failed.some((m) => m.kind === "run_failed")).toBe(true);

    const cancelled = buildConversation({
      detail: { ...runDetail, status: "cancelled", pending_approval: null },
      approvals: [],
      events: [{ ...events[0], event_type: "run_cancelled", message: "Cancelada" }],
      runState: null,
    });

    expect(cancelled.some((m) => m.kind === "run_cancelled")).toBe(true);
  });
});
