import {
  Alert,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Paper,
  Stack,
  Tab,
  Tabs,
  TextField,
  Typography,
} from "@mui/material";
import { useEffect, useMemo, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { labels } from "@/labels/pt";
import { PageHeader } from "@/components/layout/PageHeader";
import { RunStatusChip } from "@/components/common/RunStatusChip";
import { WorkflowStageChip } from "@/components/common/WorkflowStageChip";
import { WorkflowStepper } from "@/components/common/WorkflowStepper";
import { ApprovalDialog } from "@/components/common/ApprovalDialog";
import { AcceptanceCriteriaList } from "@/components/common/AcceptanceCriteriaList";
import { ArtifactList } from "@/components/common/ArtifactList";
import { ConnectionStatus, EventTimeline } from "@/components/common/EventTimeline";
import { UsageSummary } from "@/components/common/UsageSummary";
import { SafeTextBlock } from "@/components/common/SafeViewer";
import { ErrorState } from "@/components/feedback/StateViews";
import { PageSkeleton } from "@/components/feedback/Skeletons";
import { useApproveGate, useRejectGate } from "@/features/approvals/hooks";
import { useRunEventStream } from "@/features/events/useRunEventStream";
import {
  useCancelRun,
  useResumeRun,
  useRunApprovals,
  useRunArtifacts,
  useRunDetail,
  useRunEvents,
  useRunState,
  useRunUsage,
} from "@/features/runs/hooks";
import { ApiError } from "@/api/client";
import { formatDateTime } from "@/utils/format";
import { abbreviateId } from "@/utils/id";
import type {
  ImplementationReport,
  InvestigationReport,
  ReviewReport,
  TaskSpecification,
} from "@/types/domain";

type TabKey =
  | "overview"
  | "specification"
  | "investigation"
  | "implementation"
  | "review"
  | "events"
  | "artifacts"
  | "usage"
  | "git";

export function RunDetailPage() {
  const { runId = "" } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const tab = (searchParams.get("tab") as TabKey) ?? "overview";

  const detailQuery = useRunDetail(runId);
  const stateQuery = useRunState(runId);
  const eventsQuery = useRunEvents(runId);
  const artifactsQuery = useRunArtifacts(runId);
  const approvalsQuery = useRunApprovals(runId);
  const usageQuery = useRunUsage(runId);

  const cancelRun = useCancelRun(runId);
  const resumeRun = useResumeRun(runId);
  const approveGate = useApproveGate();
  const rejectGate = useRejectGate();

  const stream = useRunEventStream(runId, {
    enabled: Boolean(runId) && tab === "events",
  });

  useEffect(() => {
    if (eventsQuery.data) {
      stream.seedEvents(eventsQuery.data);
    }
  }, [eventsQuery.data, stream.seedEvents]); // eslint-disable-line react-hooks/exhaustive-deps

  const [approvalDialog, setApprovalDialog] = useState<{
    mode: "approve" | "reject";
  } | null>(null);
  const [cancelDialogOpen, setCancelDialogOpen] = useState(false);
  const [cancelReason, setCancelReason] = useState("Cancelada pelo operador.");
  const [approvalError, setApprovalError] = useState<string | null>(null);

  const detail = detailQuery.data;
  const runState = stateQuery.data;
  const mergedEvents = useMemo(() => {
    const base = eventsQuery.data ?? [];

    if (stream.events.length === 0) {
      return base;
    }

    const map = new Map<number, (typeof base)[number]>();

    for (const event of base) {
      map.set(event.sequence, event);
    }

    for (const event of stream.events) {
      map.set(event.sequence, event);
    }

    return [...map.values()].sort((a, b) => a.sequence - b.sequence);
  }, [eventsQuery.data, stream.events]);

  if (detailQuery.isLoading) {
    return <PageSkeleton />;
  }

  if (detailQuery.isError || !detail) {
    return <ErrorState onRetry={() => detailQuery.refetch()} />;
  }

  const spec = detail.task_specification as TaskSpecification | null;
  const investigation = detail.investigation_report as InvestigationReport | null;
  const implementation = detail.implementation_report as ImplementationReport | null;
  const review = detail.review_report as ReviewReport | null;
  const pending = detail.pending_approval;

  const setTab = (next: TabKey) => {
    setSearchParams({ tab: next });
  };

  const handleApproval = async (payload: { decided_by: string; comment?: string }) => {
    if (!pending || !approvalDialog) {
      return;
    }

    setApprovalError(null);

    try {
      if (approvalDialog.mode === "approve") {
        await approveGate.mutateAsync({
          approvalId: pending.approval_id,
          runId,
          ...payload,
        });
      } else {
        await rejectGate.mutateAsync({
          approvalId: pending.approval_id,
          runId,
          ...payload,
        });
      }

      setApprovalDialog(null);
      detailQuery.refetch();
    } catch (error) {
      if (error instanceof ApiError && error.code === "approval_already_decided") {
        setApprovalError(labels.approvals.alreadyDecided);
      } else {
        setApprovalError(labels.errors.generic);
      }
    }
  };

  return (
    <Stack spacing={3}>
      <PageHeader
        title={spec?.title ?? abbreviateId(runId)}
        subtitle={detail.user_request}
        breadcrumbs={[
          { label: labels.nav.dashboard, to: "/" },
          { label: labels.runs.title, to: "/runs" },
          { label: abbreviateId(runId) },
        ]}
        actions={
          <Stack direction="row" spacing={1} sx={{ flexWrap: "wrap" }}>
            <Button onClick={() => detailQuery.refetch()}>
              {labels.common.refresh}
            </Button>
            {detail.status !== "cancelled" && detail.status !== "completed" ? (
              <Button color="warning" onClick={() => setCancelDialogOpen(true)}>
                {labels.runs.cancelRun}
              </Button>
            ) : null}
            {detail.status !== "completed" && detail.status !== "cancelled" ? (
              <Button onClick={() => resumeRun.mutate()} disabled={resumeRun.isPending}>
                {labels.runs.resumeRun}
              </Button>
            ) : null}
            {pending ? (
              <>
                <Button
                  color="success"
                  onClick={() => setApprovalDialog({ mode: "approve" })}
                >
                  {labels.runDetail.approvePending}
                </Button>
                <Button
                  color="error"
                  onClick={() => setApprovalDialog({ mode: "reject" })}
                >
                  {labels.runDetail.rejectPending}
                </Button>
              </>
            ) : null}
          </Stack>
        }
      />
      <Paper sx={{ p: 2 }}>
        <Stack spacing={2}>
          <Stack
            direction="row"
            spacing={1}
            sx={{ flexWrap: "wrap", alignItems: "center" }}
          >
            <Typography variant="body2">ID: {detail.run_id}</Typography>
            <RunStatusChip status={detail.status} />
            <WorkflowStageChip stage={detail.current_stage} />
            <Typography variant="body2">
              {labels.runs.attempt}: {detail.attempt}/{detail.max_attempts}
            </Typography>
            <Typography variant="caption" color="text.secondary">
              {labels.runs.createdAt}: {formatDateTime(detail.created_at)}
            </Typography>
            <Typography variant="caption" color="text.secondary">
              {labels.runs.updatedAt}: {formatDateTime(detail.updated_at)}
            </Typography>
          </Stack>
          <WorkflowStepper currentStage={detail.current_stage} status={detail.status} />
        </Stack>
      </Paper>
      {detail.last_error ? <Alert severity="error">{detail.last_error}</Alert> : null}
      {detail.escalation_reason ? (
        <Alert severity="warning">
          {labels.runDetail.escalation}: {detail.escalation_reason}
        </Alert>
      ) : null}
      <Box>
        <Tabs
          value={tab}
          onChange={(_, value: TabKey) => setTab(value)}
          variant="scrollable"
          scrollButtons="auto"
          aria-label="Abas da execução"
        >
          <Tab value="overview" label={labels.runDetail.overview} />
          {spec ? (
            <Tab value="specification" label={labels.runDetail.specification} />
          ) : null}
          {investigation ? (
            <Tab value="investigation" label={labels.runDetail.investigation} />
          ) : null}
          {implementation ? (
            <Tab value="implementation" label={labels.runDetail.implementation} />
          ) : null}
          {review ? <Tab value="review" label={labels.runDetail.review} /> : null}
          <Tab value="events" label={labels.runDetail.events} />
          <Tab value="artifacts" label={labels.runDetail.artifacts} />
          <Tab value="usage" label={labels.runDetail.usage} />
          <Tab value="git" label={labels.runDetail.git} />
        </Tabs>
      </Box>
      <Paper sx={{ p: 2 }}>
        {tab === "overview" ? (
          <Stack spacing={2}>
            {runState?.steps.map((step) => (
              <Stack
                key={step.step_id}
                direction="row"
                spacing={1}
                sx={{ flexWrap: "wrap" }}
              >
                <WorkflowStageChip stage={step.stage} />
                <Typography variant="body2">{step.role}</Typography>
                <Typography variant="body2">{step.status}</Typography>
                {step.provider ? (
                  <Typography variant="caption">{step.provider}</Typography>
                ) : null}
                {step.model ? (
                  <Typography variant="caption">{step.model}</Typography>
                ) : null}
              </Stack>
            ))}
            {approvalsQuery.data
              ?.filter((item) => item.status === "pending")
              .map((approval) => (
                <Alert key={approval.approval_id} severity="warning">
                  {approval.message}
                </Alert>
              ))}
          </Stack>
        ) : null}
        {tab === "specification" && spec ? (
          <Stack spacing={2}>
            <Typography variant="h3">{spec.title}</Typography>
            <Typography variant="subtitle2">{labels.runDetail.objective}</Typography>
            <Typography variant="body2">{spec.objective}</Typography>
            <Typography variant="subtitle2">{labels.runDetail.context}</Typography>
            <Typography variant="body2">{spec.context}</Typography>
            {spec.constraints.length > 0 ? (
              <>
                <Typography variant="subtitle2">
                  {labels.runDetail.constraints}
                </Typography>
                {spec.constraints.map((item) => (
                  <Typography key={item} variant="body2">
                    • {item}
                  </Typography>
                ))}
              </>
            ) : null}
            <Typography variant="subtitle2">
              {labels.runDetail.acceptanceCriteria}
            </Typography>
            <AcceptanceCriteriaList criteria={spec.acceptance_criteria} />
            {spec.out_of_scope.length > 0 ? (
              <>
                <Typography variant="subtitle2">
                  {labels.runDetail.outOfScope}
                </Typography>
                {spec.out_of_scope.map((item) => (
                  <Typography key={item} variant="body2">
                    • {item}
                  </Typography>
                ))}
              </>
            ) : null}
          </Stack>
        ) : null}
        {tab === "investigation" && investigation ? (
          <Stack spacing={2}>
            <Typography variant="subtitle2">{labels.runDetail.summary}</Typography>
            <Typography variant="body2">{investigation.summary}</Typography>
            <Typography variant="subtitle2">{labels.runDetail.rootCause}</Typography>
            <Typography variant="body2">{investigation.root_cause}</Typography>
            <Typography variant="subtitle2">
              {labels.runDetail.reproductionSteps}
            </Typography>
            {investigation.reproduction_steps.map((step) => (
              <Typography key={step} variant="body2">
                • {step}
              </Typography>
            ))}
            <Typography variant="subtitle2">{labels.runDetail.evidence}</Typography>
            {investigation.evidence.map((item) => (
              <SafeTextBlock
                key={item.evidence_id}
                title={item.evidence_id}
                content={`${item.description}\nFonte: ${item.source}${item.command ? `\nComando: ${item.command}` : ""}`}
              />
            ))}
            <Typography variant="subtitle2">{labels.runDetail.hypotheses}</Typography>
            {investigation.hypotheses.map((hypothesis) => (
              <Alert
                key={hypothesis.hypothesis_id}
                severity={hypothesis.status === "confirmed" ? "success" : "info"}
              >
                {hypothesis.description} — {hypothesis.status}
              </Alert>
            ))}
            <Typography variant="subtitle2">
              {labels.runDetail.implementationPlan}
            </Typography>
            {investigation.implementation_plan.map((step) => (
              <Typography key={step.step_id} variant="body2">
                {step.step_id}: {step.description}
              </Typography>
            ))}
            <Typography variant="subtitle2">
              {labels.runDetail.recommendedTests}
            </Typography>
            {investigation.recommended_tests.map((test) => (
              <Typography key={test} variant="body2">
                • {test}
              </Typography>
            ))}
          </Stack>
        ) : null}
        {tab === "implementation" && implementation ? (
          <Stack spacing={2}>
            <Typography variant="body2">{implementation.summary}</Typography>
            <Typography variant="caption">
              Tentativa {implementation.attempt}
            </Typography>
            <Typography variant="subtitle2">{labels.runDetail.changedFiles}</Typography>
            {implementation.changed_files.map((file) => (
              <Typography key={file.path} variant="body2">
                {file.change_type}: {file.path} — {file.description}
              </Typography>
            ))}
            <Typography variant="subtitle2">{labels.runDetail.commands}</Typography>
            {implementation.commands.map((command) => (
              <SafeTextBlock
                key={command.command_id}
                title={`${command.command_id} (exit ${command.exit_code})`}
                content={command.command}
              />
            ))}
            <Typography variant="subtitle2">{labels.runDetail.tests}</Typography>
            {implementation.tests.map((test) => (
              <Typography key={test.test_id} variant="body2">
                {test.name}: {test.status} ({test.passed}/{test.failed}/{test.skipped})
              </Typography>
            ))}
            {implementation.notes.map((note) => (
              <Typography key={note} variant="body2">
                • {note}
              </Typography>
            ))}
            <Typography variant="subtitle2">
              {labels.runDetail.diffArtifact}: {implementation.diff_artifact_id}
            </Typography>
          </Stack>
        ) : null}
        {tab === "review" && review ? (
          <Stack spacing={2}>
            <Typography variant="body2">{review.summary}</Typography>
            <Typography variant="subtitle2">{labels.runDetail.verdict}</Typography>
            <Typography variant="body2">{review.verdict}</Typography>
            <AcceptanceCriteriaList
              criteria={review.acceptance_criteria.map((criterion) => ({
                criterion_id: criterion.criterion_id,
                description: criterion.details,
                status: criterion.status,
                details: criterion.details,
              }))}
            />
            <Typography variant="subtitle2">{labels.runDetail.findings}</Typography>
            {review.findings.map((finding) => (
              <Alert
                key={finding.finding_id}
                severity={finding.severity === "blocking" ? "error" : "warning"}
              >
                {finding.description} — {finding.recommendation}
              </Alert>
            ))}
          </Stack>
        ) : null}
        {tab === "events" ? (
          <Stack spacing={2}>
            <ConnectionStatus state={stream.connectionState} />
            <EventTimeline events={mergedEvents} />
          </Stack>
        ) : null}
        {tab === "artifacts" ? (
          <ArtifactList artifacts={artifactsQuery.data ?? []} />
        ) : null}
        {tab === "usage" && usageQuery.data ? (
          <UsageSummary usage={usageQuery.data} />
        ) : null}
        {tab === "git" ? (
          <Stack spacing={1}>
            <Typography variant="body2">
              {labels.runDetail.repositoryPath}: {detail.repository_path ?? "—"}
            </Typography>
            <Typography variant="body2">
              {labels.runDetail.baseBranch}: {detail.base_branch ?? "—"}
            </Typography>
            <Typography variant="body2">
              {labels.runDetail.taskBranch}: {detail.task_branch ?? "—"}
            </Typography>
            <Typography variant="body2">
              {labels.runDetail.worktree}: {detail.worktree_path ?? "—"}
            </Typography>
            <Typography variant="body2">
              {labels.runDetail.commitSha}: {detail.commit_sha ?? "—"}
            </Typography>
          </Stack>
        ) : null}
      </Paper>
      <ApprovalDialog
        open={Boolean(approvalDialog)}
        approval={
          pending
            ? {
                approval_id: pending.approval_id,
                run_id: runId,
                approval_type: pending.approval_type,
                stage: pending.stage,
                status: "pending",
                message: pending.message,
                summary: null,
                risks: [],
                artifact_ids: pending.artifact_ids,
                requested_at: pending.requested_at,
                decided_by: null,
                comment: null,
                decided_at: null,
              }
            : null
        }
        mode={approvalDialog?.mode ?? "approve"}
        loading={approveGate.isPending || rejectGate.isPending}
        error={approvalError}
        onClose={() => {
          setApprovalDialog(null);
          setApprovalError(null);
        }}
        onConfirm={handleApproval}
      />
      <Dialog open={cancelDialogOpen} onClose={() => setCancelDialogOpen(false)}>
        <DialogTitle>{labels.runs.cancelRun}</DialogTitle>
        <DialogContent>
          <Typography variant="body2" sx={{ mb: 2 }}>
            {labels.runs.cancelConfirm}
          </Typography>
          <TextField
            fullWidth
            label="Motivo"
            value={cancelReason}
            onChange={(event) => setCancelReason(event.target.value)}
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setCancelDialogOpen(false)}>
            {labels.common.cancel}
          </Button>
          <Button
            color="warning"
            onClick={async () => {
              await cancelRun.mutateAsync(cancelReason);
              setCancelDialogOpen(false);
              detailQuery.refetch();
            }}
          >
            {labels.runs.cancelRun}
          </Button>
        </DialogActions>
      </Dialog>
    </Stack>
  );
}
