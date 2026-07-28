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

export type ConversationMessageKind =
  | "user_request"
  | "task_specification"
  | "investigation_report"
  | "implementation_report"
  | "review_report"
  | "final_summary"
  | "approval_pending"
  | "approval_approved"
  | "approval_rejected"
  | "system"
  | "run_failed"
  | "run_cancelled"
  | "progress";

export interface OperationalEventGroup {
  events: EventView[];
}

export interface ConversationMessageBase {
  id: string;
  anchorId: string;
  kind: ConversationMessageKind;
  stage?: WorkflowStage;
  timestamp?: string;
  operationalEvents?: OperationalEventGroup;
}

export interface UserRequestMessage extends ConversationMessageBase {
  kind: "user_request";
  content: string;
}

export interface TaskSpecificationMessage extends ConversationMessageBase {
  kind: "task_specification";
  specification: TaskSpecification;
  stepMeta?: StepMeta;
}

export interface InvestigationReportMessage extends ConversationMessageBase {
  kind: "investigation_report";
  report: InvestigationReport;
  stepMeta?: StepMeta;
}

export interface ImplementationReportMessage extends ConversationMessageBase {
  kind: "implementation_report";
  report: ImplementationReport;
  stepMeta?: StepMeta;
}

export interface ReviewReportMessage extends ConversationMessageBase {
  kind: "review_report";
  report: ReviewReport;
  stepMeta?: StepMeta;
}

export interface FinalSummaryMessage extends ConversationMessageBase {
  kind: "final_summary";
  summary: Record<string, unknown>;
}

export interface ApprovalPendingMessage extends ConversationMessageBase {
  kind: "approval_pending";
  approval: ApprovalView;
}

export interface ApprovalDecidedMessage extends ConversationMessageBase {
  kind: "approval_approved" | "approval_rejected";
  approval: ApprovalView;
}

export interface SystemMessage extends ConversationMessageBase {
  kind: "system";
  content: string;
}

export interface RunFailedMessage extends ConversationMessageBase {
  kind: "run_failed";
  error: string;
}

export interface RunCancelledMessage extends ConversationMessageBase {
  kind: "run_cancelled";
  reason?: string;
}

export interface ProgressMessage extends ConversationMessageBase {
  kind: "progress";
  agentRole: string | null;
  stage: WorkflowStage;
  message: string;
}

export type ConversationMessage =
  | UserRequestMessage
  | TaskSpecificationMessage
  | InvestigationReportMessage
  | ImplementationReportMessage
  | ReviewReportMessage
  | FinalSummaryMessage
  | ApprovalPendingMessage
  | ApprovalDecidedMessage
  | SystemMessage
  | RunFailedMessage
  | RunCancelledMessage
  | ProgressMessage;

export interface StepMeta {
  provider?: string | null;
  model?: string | null;
  tier?: string | null;
  durationMs?: number | null;
  status?: string;
}

export interface BuildConversationInput {
  detail: RunDetail;
  approvals: ApprovalView[];
  events: EventView[];
  runState?: RunState | null;
}

export type GraphNodeState =
  | "pending"
  | "running"
  | "waiting_approval"
  | "completed"
  | "failed"
  | "cancelled"
  | "rejected";

export const PIPELINE_STAGES: WorkflowStage[] = [
  "product_owner",
  "investigation",
  "implementation",
  "review",
  "final_summary",
];
