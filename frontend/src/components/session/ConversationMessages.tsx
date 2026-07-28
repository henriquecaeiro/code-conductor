import {
  Accordion,
  AccordionDetails,
  AccordionSummary,
  Alert,
  Box,
  Button,
  Collapse,
  Stack,
  Typography,
} from "@mui/material";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import { labels } from "@/labels/pt";
import { figmaTokens } from "@/app/theme/figmaTokens";
import { summarizeOperationalEvents } from "@/features/session/operationalEvents";
import type { OperationalEventGroup } from "@/features/session/types";
import { AgentAvatar, AgentBadge } from "@/components/session/AgentAvatar";
import { MessageMetadata } from "@/components/session/LiveConnectionIndicator";
import type { AgentKey } from "@/features/session/agentConfig";
import { AcceptanceCriteriaList } from "@/components/common/AcceptanceCriteriaList";
import { SafeTextBlock } from "@/components/common/SafeViewer";
import type {
  InvestigationReport,
  ImplementationReport,
  ReviewReport,
  TaskSpecification,
} from "@/types/domain";

function MessageShell({
  anchorId,
  agentKey,
  children,
  metadata,
}: {
  anchorId: string;
  agentKey: AgentKey;
  children: React.ReactNode;
  metadata?: React.ReactNode;
}) {
  return (
    <Box
      id={anchorId}
      sx={{
        display: "flex",
        gap: 1.5,
        py: 1.5,
        scrollMarginTop: 96,
      }}
    >
      <AgentAvatar agentKey={agentKey} />
      <Box sx={{ flex: 1, minWidth: 0 }}>
        <Typography variant="subtitle2" sx={{ mb: 0.5 }}>
          {agentKey === "user" ? (
            labels.session.you
          ) : (
            <AgentBadge agentKey={agentKey} />
          )}
        </Typography>
        <Box>{children}</Box>
        {metadata}
      </Box>
    </Box>
  );
}

function OperationalDetails({ group }: { group?: OperationalEventGroup }) {
  if (!group || group.events.length === 0) {
    return null;
  }

  const lines = summarizeOperationalEvents(group.events);

  return (
    <Accordion elevation={0} sx={{ mt: 1, bgcolor: "transparent" }}>
      <AccordionSummary
        expandIcon={<ExpandMoreIcon />}
        aria-controls="operational-content"
      >
        <Typography variant="caption">
          {labels.runDetail.operationalActivity}
        </Typography>
      </AccordionSummary>
      <AccordionDetails id="operational-content">
        {lines.map((line) => (
          <Typography key={line} variant="caption" sx={{ display: "block" }}>
            {line}
          </Typography>
        ))}
      </AccordionDetails>
    </Accordion>
  );
}

export function UserMessage({
  anchorId,
  content,
  timestamp,
}: {
  anchorId: string;
  content: string;
  timestamp?: string;
}) {
  return (
    <MessageShell
      anchorId={anchorId}
      agentKey="user"
      metadata={timestamp ? <MessageMetadata timestamp={timestamp} /> : undefined}
    >
      <Typography variant="body2">{content}</Typography>
    </MessageShell>
  );
}

export function TaskSpecificationMessageView({
  anchorId,
  specification,
  stepMeta,
  operationalEvents,
  timestamp,
}: {
  anchorId: string;
  specification: TaskSpecification;
  stepMeta?: {
    provider?: string | null;
    model?: string | null;
    tier?: string | null;
    durationMs?: number | null;
  };
  operationalEvents?: OperationalEventGroup;
  timestamp?: string;
}) {
  return (
    <MessageShell
      anchorId={anchorId}
      agentKey="product_owner"
      metadata={
        <MessageMetadata
          provider={stepMeta?.provider}
          model={stepMeta?.model}
          tier={stepMeta?.tier}
          durationMs={stepMeta?.durationMs}
          timestamp={timestamp}
        />
      }
    >
      <Typography variant="subtitle2">{specification.title}</Typography>
      <Typography variant="body2" sx={{ mt: 0.5 }}>
        {specification.objective}
      </Typography>
      <Typography
        variant="caption"
        color="text.secondary"
        sx={{ mt: 1, display: "block" }}
      >
        {specification.acceptance_criteria.length} {labels.session.criteriaCount}
      </Typography>
      <Collapse in>
        <Accordion elevation={0}>
          <AccordionSummary expandIcon={<ExpandMoreIcon />}>
            <Typography variant="caption">{labels.common.details}</Typography>
          </AccordionSummary>
          <AccordionDetails>
            <Typography variant="body2">{specification.context}</Typography>
            <AcceptanceCriteriaList criteria={specification.acceptance_criteria} />
            {specification.constraints.map((item) => (
              <Typography key={item} variant="body2">
                • {item}
              </Typography>
            ))}
            {specification.out_of_scope.map((item) => (
              <Typography key={item} variant="body2">
                • {item}
              </Typography>
            ))}
          </AccordionDetails>
        </Accordion>
      </Collapse>
      <OperationalDetails group={operationalEvents} />
    </MessageShell>
  );
}

export function InvestigationMessageView({
  anchorId,
  report,
  stepMeta,
  operationalEvents,
  timestamp,
}: {
  anchorId: string;
  report: InvestigationReport;
  stepMeta?: {
    provider?: string | null;
    model?: string | null;
    tier?: string | null;
    durationMs?: number | null;
  };
  operationalEvents?: OperationalEventGroup;
  timestamp?: string;
}) {
  return (
    <MessageShell
      anchorId={anchorId}
      agentKey="investigator"
      metadata={
        <MessageMetadata
          provider={stepMeta?.provider}
          model={stepMeta?.model}
          tier={stepMeta?.tier}
          durationMs={stepMeta?.durationMs}
          timestamp={timestamp}
        />
      }
    >
      <Typography variant="body2">{report.summary}</Typography>
      <Typography
        variant="caption"
        color="text.secondary"
        sx={{ mt: 1, display: "block" }}
      >
        {labels.runDetail.rootCause}: {report.root_cause}
      </Typography>
      <Accordion elevation={0} sx={{ mt: 1 }}>
        <AccordionSummary expandIcon={<ExpandMoreIcon />}>
          <Typography variant="caption">{labels.common.details}</Typography>
        </AccordionSummary>
        <AccordionDetails>
          {report.evidence.map((item) => (
            <SafeTextBlock
              key={item.evidence_id}
              title={item.evidence_id}
              content={item.description}
            />
          ))}
          {report.hypotheses.map((h) => (
            <Typography key={h.hypothesis_id} variant="body2">
              {h.description} — {h.status}
            </Typography>
          ))}
          {report.recommended_tests.map((test) => (
            <Typography key={test} variant="body2">
              • {test}
            </Typography>
          ))}
        </AccordionDetails>
      </Accordion>
      <OperationalDetails group={operationalEvents} />
    </MessageShell>
  );
}

export function ImplementationMessageView({
  anchorId,
  report,
  stepMeta,
  operationalEvents,
  timestamp,
}: {
  anchorId: string;
  report: ImplementationReport;
  stepMeta?: {
    provider?: string | null;
    model?: string | null;
    tier?: string | null;
    durationMs?: number | null;
  };
  operationalEvents?: OperationalEventGroup;
  timestamp?: string;
}) {
  const passed = report.tests.reduce((sum, t) => sum + t.passed, 0);

  return (
    <MessageShell
      anchorId={anchorId}
      agentKey="implementer"
      metadata={
        <MessageMetadata
          provider={stepMeta?.provider}
          model={stepMeta?.model}
          tier={stepMeta?.tier}
          durationMs={stepMeta?.durationMs}
          timestamp={timestamp}
        />
      }
    >
      <Typography variant="body2">{report.summary}</Typography>
      <Typography
        variant="caption"
        color="text.secondary"
        sx={{ mt: 1, display: "block" }}
      >
        {labels.session.attempt} {report.attempt} · {report.changed_files.length}{" "}
        {labels.session.filesChanged} · {passed} testes aprovados
      </Typography>
      <Accordion elevation={0} sx={{ mt: 1 }}>
        <AccordionSummary expandIcon={<ExpandMoreIcon />}>
          <Typography variant="caption">{labels.common.details}</Typography>
        </AccordionSummary>
        <AccordionDetails>
          {report.changed_files.map((file) => (
            <Typography key={file.path} variant="body2">
              {file.change_type}: {file.path}
            </Typography>
          ))}
          {report.commands.map((cmd) => (
            <SafeTextBlock
              key={cmd.command_id}
              title={cmd.command_id}
              content={cmd.command}
            />
          ))}
        </AccordionDetails>
      </Accordion>
      <OperationalDetails group={operationalEvents} />
    </MessageShell>
  );
}

export function ReviewMessageView({
  anchorId,
  report,
  stepMeta,
  operationalEvents,
  timestamp,
}: {
  anchorId: string;
  report: ReviewReport;
  stepMeta?: {
    provider?: string | null;
    model?: string | null;
    tier?: string | null;
    durationMs?: number | null;
  };
  operationalEvents?: OperationalEventGroup;
  timestamp?: string;
}) {
  const blocking = report.findings.filter((f) => f.severity === "blocking").length;

  return (
    <MessageShell
      anchorId={anchorId}
      agentKey="reviewer"
      metadata={
        <MessageMetadata
          provider={stepMeta?.provider}
          model={stepMeta?.model}
          tier={stepMeta?.tier}
          durationMs={stepMeta?.durationMs}
          timestamp={timestamp}
        />
      }
    >
      <Typography variant="body2">{report.summary}</Typography>
      <Typography
        variant="caption"
        color="text.secondary"
        sx={{ mt: 1, display: "block" }}
      >
        {labels.runDetail.verdict}: {report.verdict} · {blocking} bloqueante(s)
      </Typography>
      <Accordion elevation={0} sx={{ mt: 1 }}>
        <AccordionSummary expandIcon={<ExpandMoreIcon />}>
          <Typography variant="caption">{labels.common.details}</Typography>
        </AccordionSummary>
        <AccordionDetails>
          {report.findings.map((finding) => (
            <Alert
              key={finding.finding_id}
              severity={finding.severity === "blocking" ? "error" : "warning"}
              sx={{ mb: 1 }}
            >
              {finding.description}
            </Alert>
          ))}
        </AccordionDetails>
      </Accordion>
      <OperationalDetails group={operationalEvents} />
    </MessageShell>
  );
}

export function FinalSummaryMessageView({
  anchorId,
  summary,
  timestamp,
}: {
  anchorId: string;
  summary: Record<string, unknown>;
  timestamp?: string;
}) {
  const text =
    typeof summary.summary === "string"
      ? summary.summary
      : typeof summary.outcome === "string"
        ? summary.outcome
        : labels.session.finalSummary;

  return (
    <MessageShell
      anchorId={anchorId}
      agentKey="system"
      metadata={timestamp ? <MessageMetadata timestamp={timestamp} /> : undefined}
    >
      <Alert
        severity="success"
        sx={{ bgcolor: "success.light", color: "success.contrastText" }}
      >
        <Typography variant="subtitle2">{labels.session.finalSummary}</Typography>
        <Typography variant="body2">{text}</Typography>
      </Alert>
    </MessageShell>
  );
}

export function ProgressMessageView({
  anchorId,
  message,
  stage,
}: {
  anchorId: string;
  message: string;
  stage: string;
}) {
  return (
    <MessageShell
      anchorId={anchorId}
      agentKey={
        stage === "product_owner"
          ? "product_owner"
          : stage === "investigation"
            ? "investigator"
            : stage === "implementation"
              ? "implementer"
              : "reviewer"
      }
    >
      <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
        <Box
          sx={{
            width: 8,
            height: 8,
            borderRadius: "50%",
            bgcolor: "info.main",
            animation: "pulse 1.2s infinite",
            "@keyframes pulse": {
              "0%, 100%": { opacity: 0.4 },
              "50%": { opacity: 1 },
            },
            "@media (prefers-reduced-motion: reduce)": { animation: "none" },
          }}
        />
        <Typography variant="body2">{message}</Typography>
      </Stack>
    </MessageShell>
  );
}

export function SystemMessageView({
  anchorId,
  content,
}: {
  anchorId: string;
  content: string;
}) {
  return (
    <MessageShell anchorId={anchorId} agentKey="system">
      <Typography variant="caption" color="text.secondary">
        {content}
      </Typography>
    </MessageShell>
  );
}

export function ErrorMessageView({
  anchorId,
  error,
  timestamp,
}: {
  anchorId: string;
  error: string;
  timestamp?: string;
}) {
  return (
    <MessageShell
      anchorId={anchorId}
      agentKey="system"
      metadata={timestamp ? <MessageMetadata timestamp={timestamp} /> : undefined}
    >
      <Alert severity="error">
        <Typography variant="subtitle2">{labels.session.failed}</Typography>
        <Typography variant="body2">{error}</Typography>
      </Alert>
    </MessageShell>
  );
}

export function CancelledMessageView({
  anchorId,
  reason,
  timestamp,
}: {
  anchorId: string;
  reason?: string;
  timestamp?: string;
}) {
  return (
    <MessageShell
      anchorId={anchorId}
      agentKey="system"
      metadata={timestamp ? <MessageMetadata timestamp={timestamp} /> : undefined}
    >
      <Alert severity="warning">
        <Typography variant="subtitle2">{labels.session.cancelled}</Typography>
        {reason ? <Typography variant="body2">{reason}</Typography> : null}
      </Alert>
    </MessageShell>
  );
}

export function ApprovalMessageView({
  anchorId,
  approval,
  onApprove,
  onReject,
  loading,
}: {
  anchorId: string;
  approval: {
    approval_id: string;
    message: string;
    approval_type: string;
    status: string;
    decided_by?: string | null;
    comment?: string | null;
    decided_at?: string | null;
  };
  onApprove?: () => void;
  onReject?: () => void;
  loading?: boolean;
}) {
  const isPending = approval.status === "pending";

  return (
    <MessageShell anchorId={anchorId} agentKey="system">
      <Box
        sx={{
          p: 2,
          borderRadius: `${figmaTokens.radiusLg}px`,
          border: isPending ? 1 : 1,
          borderColor: isPending ? figmaTokens.warning : figmaTokens.border,
          bgcolor: isPending ? figmaTokens.warningCard : figmaTokens.surfaceRaised,
        }}
      >
        <Typography
          sx={{
            color: isPending ? figmaTokens.warning : figmaTokens.success,
            fontWeight: 700,
            fontSize: "0.6875rem",
            letterSpacing: "0.04em",
            textTransform: "uppercase",
          }}
        >
          {isPending ? "DECISION NEEDED" : labels.session.approvalApproved}
        </Typography>
        <Typography variant="body2" sx={{ mt: 0.5, color: figmaTokens.textPrimary }}>
          {approval.message}
        </Typography>
        {!isPending && approval.decided_by ? (
          <Typography
            variant="caption"
            color="text.secondary"
            sx={{ mt: 1, display: "block" }}
          >
            {labels.session.by} {approval.decided_by}
            {approval.decided_at
              ? ` ${labels.session.at} ${new Date(approval.decided_at).toLocaleString("pt-BR")}`
              : ""}
          </Typography>
        ) : null}
        {isPending && onApprove && onReject ? (
          <Stack direction="row" spacing={1} sx={{ mt: 2, justifyContent: "flex-end" }}>
            <Button color="error" onClick={onReject} disabled={loading}>
              {labels.runDetail.rejectPending}
            </Button>
            <Button
              color="success"
              variant="contained"
              onClick={onApprove}
              disabled={loading}
            >
              {labels.runDetail.approveAndContinue}
            </Button>
          </Stack>
        ) : null}
      </Box>
    </MessageShell>
  );
}
