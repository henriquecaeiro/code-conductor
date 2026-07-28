import {
  Alert,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Grid,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { useEffect, useMemo, useState } from "react";
import { labels } from "@/labels/pt";
import { figmaTokens } from "@/app/theme/figmaTokens";
import { ApprovalDialog } from "@/components/common/ApprovalDialog";
import { SurfaceCard } from "@/components/figma/SurfaceCard";
import { FigmaStatusPill } from "@/components/figma/FigmaStatusPill";
import { ErrorState } from "@/components/feedback/StateViews";
import { PageSkeleton } from "@/components/feedback/Skeletons";
import { useApproveGate, useRejectGate } from "@/features/approvals/hooks";
import { useRunEventStream } from "@/features/events/useRunEventStream";
import { RuntimeConfigurationEditorDialog } from "@/components/runtime/RuntimeConfigurationEditorDialog";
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
import { abbreviateId } from "@/utils/id";
import { SessionChat } from "@/components/session/SessionChat";
import { SessionInspector } from "@/components/session/SessionInspector";
import {
  MobileInspectorDrawer,
  SessionHeader,
} from "@/components/session/SessionHeader";
import { WorkflowGraph } from "@/components/session/WorkflowGraph";
import type { ApprovalView } from "@/types/domain";

export function SessionWorkspace({ runId }: { runId: string }) {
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

  const stream = useRunEventStream(runId, { enabled: Boolean(runId) });

  useEffect(() => {
    if (eventsQuery.data) {
      stream.seedEvents(eventsQuery.data);
    }
  }, [eventsQuery.data, stream.seedEvents]); // eslint-disable-line react-hooks/exhaustive-deps

  const [approvalDialog, setApprovalDialog] = useState<{
    mode: "approve" | "reject";
    approval: ApprovalView | null;
  } | null>(null);
  const [approvalError, setApprovalError] = useState<string | null>(null);
  const [inspectorOpen, setInspectorOpen] = useState(false);
  const [scrollAnchor, setScrollAnchor] = useState<string | null>(null);
  const [cancelDialogOpen, setCancelDialogOpen] = useState(false);
  const [cancelReason, setCancelReason] = useState("Cancelada pelo operador.");
  const [runtimeEditorOpen, setRuntimeEditorOpen] = useState(false);

  const detail = detailQuery.data;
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

  const approvals = approvalsQuery.data ?? [];
  const pending = detail.pending_approval;

  const openApprovalDialog = (approvalId: string, mode: "approve" | "reject") => {
    const approval =
      approvals.find((item) => item.approval_id === approvalId) ??
      (pending?.approval_id === approvalId
        ? {
            approval_id: pending.approval_id,
            run_id: runId,
            approval_type: pending.approval_type,
            stage: pending.stage,
            status: "pending" as const,
            message: pending.message,
            summary: null,
            risks: [],
            artifact_ids: pending.artifact_ids,
            requested_at: pending.requested_at,
            decided_by: null,
            comment: null,
            decided_at: null,
          }
        : null);

    setApprovalDialog({ mode, approval });
    setApprovalError(null);
  };

  const handleApproval = async (payload: { decided_by: string; comment?: string }) => {
    if (!approvalDialog?.approval) {
      return;
    }

    setApprovalError(null);

    try {
      if (approvalDialog.mode === "approve") {
        await approveGate.mutateAsync({
          approvalId: approvalDialog.approval.approval_id,
          runId,
          ...payload,
        });
      } else {
        await rejectGate.mutateAsync({
          approvalId: approvalDialog.approval.approval_id,
          runId,
          ...payload,
        });
      }

      setApprovalDialog(null);
      detailQuery.refetch();
      approvalsQuery.refetch();
    } catch (error) {
      if (error instanceof ApiError && error.code === "approval_already_decided") {
        setApprovalError(labels.approvals.alreadyDecided);
      } else {
        setApprovalError(labels.errors.generic);
      }
    }
  };

  const canEditRuntime =
    detail.status === "created" &&
    (stateQuery.data?.steps?.length ?? 0) === 0 &&
    Boolean(detail.execution_configuration);

  return (
    <Stack spacing={2}>
      <SessionHeader
        detail={detail}
        connectionState={stream.connectionState}
        onRefresh={() => detailQuery.refetch()}
        onCancel={() => setCancelDialogOpen(true)}
        onResume={() => resumeRun.mutate()}
        onOpenInspector={() => setInspectorOpen(true)}
        inspectorOpen={inspectorOpen}
        actionsDisabled={cancelRun.isPending || resumeRun.isPending}
      />

      {canEditRuntime ? (
        <Button size="small" onClick={() => setRuntimeEditorOpen(true)}>
          Editar configuração dos agentes
        </Button>
      ) : null}
      {detail.status !== "created" && detail.execution_configuration ? (
        <Typography variant="caption" color="text.secondary">
          A configuração é bloqueada após o início da sessão.
        </Typography>
      ) : null}

      <SurfaceCard title="Workflow" subtitle="Pipeline progress">
        <WorkflowGraph
          detail={detail}
          runState={stateQuery.data}
          onFocusStage={(anchorId) => setScrollAnchor(anchorId)}
        />
      </SurfaceCard>

      {pending && detail.status === "waiting_approval" ? (
        <Alert
          severity="warning"
          sx={{ bgcolor: figmaTokens.warningCard, color: figmaTokens.warningText }}
          action={
            <Button
              size="small"
              color="inherit"
              onClick={() => openApprovalDialog(pending.approval_id, "approve")}
            >
              {labels.runDetail.approvePending}
            </Button>
          }
        >
          {pending.message}
        </Alert>
      ) : null}

      {detail.last_error && detail.status === "failed" ? (
        <Alert severity="error">{detail.last_error}</Alert>
      ) : null}

      <Grid container spacing={2}>
        <Grid size={{ xs: 12, lg: 8 }}>
          <SurfaceCard
            title="Live activity"
            action={<FigmaStatusPill label="LIVE" variant="info" />}
          >
            <SessionChat
              detail={detail}
              approvals={approvals}
              events={mergedEvents}
              runState={stateQuery.data}
              onApprove={(id) => openApprovalDialog(id, "approve")}
              onReject={(id) => openApprovalDialog(id, "reject")}
              approvalLoading={approveGate.isPending || rejectGate.isPending}
              scrollToAnchor={scrollAnchor}
              embedded
            />
          </SurfaceCard>
        </Grid>
        <Grid size={{ xs: 12, lg: 4 }} sx={{ display: { xs: "none", lg: "block" } }}>
          <SurfaceCard title="Run inspector" subtitle={abbreviateId(runId)}>
            <SessionInspector
              detail={detail}
              runState={stateQuery.data}
              usage={usageQuery.data}
              artifacts={artifactsQuery.data ?? []}
              embedded
            />
          </SurfaceCard>
        </Grid>
      </Grid>

      <MobileInspectorDrawer
        open={inspectorOpen}
        onClose={() => setInspectorOpen(false)}
      >
        <SessionInspector
          detail={detail}
          runState={stateQuery.data}
          usage={usageQuery.data}
          artifacts={artifactsQuery.data ?? []}
          embedded
        />
      </MobileInspectorDrawer>

      <ApprovalDialog
        open={Boolean(approvalDialog)}
        approval={approvalDialog?.approval ?? null}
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
          <Box sx={{ mb: 2 }}>{labels.runs.cancelConfirm}</Box>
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
            disabled={cancelRun.isPending}
          >
            {labels.runs.cancelRun}
          </Button>
        </DialogActions>
      </Dialog>

      {detail.execution_configuration ? (
        <RuntimeConfigurationEditorDialog
          runId={runId}
          open={runtimeEditorOpen}
          onClose={() => setRuntimeEditorOpen(false)}
          initialConfiguration={detail.execution_configuration}
          onSaved={() => detailQuery.refetch()}
        />
      ) : null}
    </Stack>
  );
}
