import type { WorkflowStage } from "@/types/domain";

export type AgentKey =
  "user" | "product_owner" | "investigator" | "implementer" | "reviewer" | "system";

export interface AgentVisual {
  key: AgentKey;
  label: string;
  role: string;
  light: string;
  dark: string;
}

const AGENTS: Record<AgentKey, AgentVisual> = {
  user: {
    key: "user",
    label: "Você",
    role: "Solicitante",
    light: "#1565c0",
    dark: "#4fc3f7",
  },
  product_owner: {
    key: "product_owner",
    label: "Product Owner",
    role: "Especificação",
    light: "#6a1b9a",
    dark: "#ce93d8",
  },
  investigator: {
    key: "investigator",
    label: "Investigador",
    role: "Investigação",
    light: "#00838f",
    dark: "#4dd0e1",
  },
  implementer: {
    key: "implementer",
    label: "Implementador",
    role: "Implementação",
    light: "#ef6c00",
    dark: "#ffb74d",
  },
  reviewer: {
    key: "reviewer",
    label: "Revisor",
    role: "Revisão",
    light: "#2e7d32",
    dark: "#81c784",
  },
  system: {
    key: "system",
    label: "CodeConductor",
    role: "Sistema",
    light: "#455a64",
    dark: "#90a4ae",
  },
};

export function agentForStage(stage: WorkflowStage): AgentVisual {
  switch (stage) {
    case "product_owner":
      return AGENTS.product_owner;
    case "investigation":
      return AGENTS.investigator;
    case "implementation":
      return AGENTS.implementer;
    case "review":
      return AGENTS.reviewer;
    case "final_summary":
      return AGENTS.system;
    default:
      return AGENTS.system;
  }
}

export function getAgent(key: AgentKey): AgentVisual {
  return AGENTS[key];
}

export const agentColors = {
  product_owner: { light: "#6a1b9a", dark: "#ce93d8" },
  investigator: { light: "#00838f", dark: "#4dd0e1" },
  implementer: { light: "#ef6c00", dark: "#ffb74d" },
  reviewer: { light: "#2e7d32", dark: "#81c784" },
  system: { light: "#455a64", dark: "#90a4ae" },
  user: { light: "#1565c0", dark: "#4fc3f7" },
} as const;
