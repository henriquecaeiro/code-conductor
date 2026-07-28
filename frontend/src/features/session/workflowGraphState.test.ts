import { describe, expect, it } from "vitest";
import {
  graphNodeLabel,
  resolveGraphNodeState,
  stageProgressState,
} from "@/features/session/workflowGraphState";
import { runDetail } from "@/test/fixtures";

describe("workflowGraphState", () => {
  it("marks completed stages before current index", () => {
    const state = resolveGraphNodeState("investigation", {
      ...runDetail,
      current_stage: "implementation",
      status: "running",
    });

    expect(state).toBe("completed");
  });

  it("marks waiting approval on current stage", () => {
    const state = resolveGraphNodeState("product_owner", runDetail, null);

    expect(state).toBe("waiting_approval");
    expect(graphNodeLabel(state)).toBe("Aguardando sua aprovação");
  });

  it("uses indeterminate progress for active stage", () => {
    const progress = stageProgressState("product_owner", {
      ...runDetail,
      status: "running",
      pending_approval: null,
    });

    expect(progress).toBe("active_indeterminate");
  });

  it("labels cancelled and failed graph states", () => {
    expect(graphNodeLabel("cancelled")).toBe("Cancelada");
    expect(graphNodeLabel("failed")).toBe("Falhou");
    expect(graphNodeLabel("pending")).toBe("Aguardando");
  });
});
