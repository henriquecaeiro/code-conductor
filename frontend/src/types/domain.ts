import type { components } from "@/api/generated/schema";

export type RunSummary = components["schemas"]["RunSummary"];
export type RunDetail = components["schemas"]["RunDetail"];
export type RunState = components["schemas"]["RunState"];
export type EventView = components["schemas"]["EventView"];
export type ArtifactView = components["schemas"]["ArtifactView"];
export type ApprovalView = components["schemas"]["ApprovalView"];
export type UsageReport = components["schemas"]["UsageReport"];
export type ReadinessResponse = components["schemas"]["ReadinessResponse"];
export type WorkflowStatus = components["schemas"]["WorkflowStatus"];
export type WorkflowStage = components["schemas"]["WorkflowStage"];
export type ApprovalType = components["schemas"]["ApprovalType"];
export type ApprovalStatus = components["schemas"]["ApprovalStatus"];
export type ExecutionMode = components["schemas"]["ExecutionMode"];
export type ReasoningEffort = components["schemas"]["ReasoningEffort"];
export type ExecutionConfiguration = components["schemas"]["ExecutionConfiguration"];
export type StageExecutionProfile = components["schemas"]["StageExecutionProfile"];
export type RunExecutionConfiguration =
  components["schemas"]["RunExecutionConfigurationView"];
export type RunStageProfile = components["schemas"]["RunStageProfile"];
export type RuntimeCatalog = components["schemas"]["RuntimeCatalog"];
export type RuntimeProviderCatalog = components["schemas"]["RuntimeProviderCatalog"];

export type TaskSpecification = {
  title: string;
  objective: string;
  context: string;
  constraints: string[];
  acceptance_criteria: Array<{
    criterion_id: string;
    description: string;
    verification: string;
  }>;
  out_of_scope: string[];
};

export type InvestigationReport = {
  summary: string;
  root_cause: string;
  reproduction_steps: string[];
  evidence: Array<{
    evidence_id: string;
    description: string;
    source: string;
    command?: string | null;
  }>;
  hypotheses: Array<{
    hypothesis_id: string;
    description: string;
    status: string;
    rationale: string;
    evidence_ids: string[];
  }>;
  implementation_plan: Array<{
    step_id: string;
    description: string;
    affected_files: string[];
    verification: string;
  }>;
  recommended_tests: string[];
};

export type ImplementationReport = {
  summary: string;
  attempt: number;
  changed_files: Array<{
    path: string;
    change_type: string;
    description: string;
  }>;
  commands: Array<{
    command_id: string;
    command: string;
    exit_code: number;
    duration_ms: number;
    stdout_artifact_id?: string | null;
    stderr_artifact_id?: string | null;
  }>;
  tests: Array<{
    test_id: string;
    name: string;
    command_id: string;
    status: string;
    passed: number;
    failed: number;
    skipped: number;
    output_artifact_id?: string | null;
  }>;
  diff_artifact_id: string;
  notes: string[];
};

export type ReviewReport = {
  summary: string;
  implementation_attempt: number;
  verdict: string;
  reviewed_diff_artifact_id: string;
  acceptance_criteria: Array<{
    criterion_id: string;
    status: string;
    details: string;
    evidence_artifact_ids: string[];
  }>;
  findings: Array<{
    finding_id: string;
    severity: string;
    description: string;
    recommendation: string;
    affected_file?: string | null;
    line?: number | null;
  }>;
  commands: ImplementationReport["commands"];
  tests: ImplementationReport["tests"];
  notes: string[];
};
