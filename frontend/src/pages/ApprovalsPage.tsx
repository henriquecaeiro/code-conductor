import {
  Stack,
  Button,
  FormControl,
  InputLabel,
  MenuItem,
  Select,
  Alert,
} from "@mui/material";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { labels } from "@/labels/pt";
import { figmaTokens } from "@/app/theme/figmaTokens";
import { PageHero } from "@/components/figma/PageHero";
import { SurfaceCard } from "@/components/figma/SurfaceCard";
import { ApprovalCard } from "@/components/common/ApprovalCard";
import { ApprovalDialog } from "@/components/common/ApprovalDialog";
import { ErrorState, EmptyState } from "@/components/feedback/StateViews";
import { TableSkeleton } from "@/components/feedback/Skeletons";
import { useApproveGate, useRejectGate } from "@/features/approvals/hooks";
import { usePendingApprovalsAcrossRuns } from "@/features/approvals/usePendingApprovalsAcrossRuns";
import { ApiError } from "@/api/client";
import type { ApprovalView } from "@/types/domain";

export function ApprovalsPage() {
  const navigate = useNavigate();
  const pendingQuery = usePendingApprovalsAcrossRuns();
  const [filter, setFilter] = useState<"pending" | "all">("pending");
  const [selected, setSelected] = useState<ApprovalView | null>(null);
  const [dialogMode, setDialogMode] = useState<"approve" | "reject">("approve");
  const [error, setError] = useState<string | null>(null);

  const approveGate = useApproveGate();
  const rejectGate = useRejectGate();

  const allApprovals = useMemo(() => {
    const data = pendingQuery.approvals;

    if (filter === "pending") {
      return data;
    }

    return data;
  }, [pendingQuery.approvals, filter]);

  const openDialog = (approval: ApprovalView, mode: "approve" | "reject") => {
    setSelected(approval);
    setDialogMode(mode);
    setError(null);
  };

  const handleConfirm = async (payload: { decided_by: string; comment?: string }) => {
    if (!selected) {
      return;
    }

    setError(null);

    try {
      if (dialogMode === "approve") {
        await approveGate.mutateAsync({
          approvalId: selected.approval_id,
          runId: selected.run_id,
          ...payload,
        });
      } else {
        await rejectGate.mutateAsync({
          approvalId: selected.approval_id,
          runId: selected.run_id,
          ...payload,
        });
      }

      setSelected(null);
      pendingQuery.refetch();
    } catch (err) {
      if (err instanceof ApiError && err.code === "approval_already_decided") {
        setError(labels.approvals.alreadyDecided);
      } else {
        setError(labels.errors.generic);
      }
    }
  };

  return (
    <Stack spacing={3}>
      <PageHero
        eyebrow="APPROVALS"
        title={labels.approvals.title}
        showNewSession={false}
      />
      <SurfaceCard>
        <FormControl sx={{ minWidth: 200, mb: 2 }}>
          <InputLabel>Filtro</InputLabel>
          <Select
            label="Filtro"
            value={filter}
            onChange={(event) => setFilter(event.target.value as "pending" | "all")}
          >
            <MenuItem value="pending">{labels.approvals.pendingOnly}</MenuItem>
            <MenuItem value="all">{labels.approvals.all}</MenuItem>
          </Select>
        </FormControl>
        {pendingQuery.partialError ? (
          <Alert severity="warning">{labels.approvals.partialError}</Alert>
        ) : null}
        {pendingQuery.isLoading ? <TableSkeleton /> : null}
        {pendingQuery.isError ? (
          <ErrorState onRetry={() => pendingQuery.refetch()} />
        ) : null}
        {allApprovals.length === 0 && !pendingQuery.isLoading ? (
          <EmptyState message={labels.approvals.empty} />
        ) : null}
        <Stack spacing={2}>
          {allApprovals.map((approval) => (
            <Stack key={approval.approval_id} spacing={1}>
              <ApprovalCard
                approval={approval}
                onDecide={() => openDialog(approval, "approve")}
              />
              <Stack direction="row" spacing={1}>
                <Button
                  size="small"
                  sx={{ bgcolor: figmaTokens.successSoft, color: figmaTokens.success }}
                  onClick={() => openDialog(approval, "approve")}
                >
                  {labels.approvals.approve}
                </Button>
                <Button
                  size="small"
                  sx={{ color: figmaTokens.error }}
                  onClick={() => openDialog(approval, "reject")}
                >
                  {labels.approvals.reject}
                </Button>
                <Button
                  size="small"
                  sx={{ color: figmaTokens.accentCyan }}
                  onClick={() => navigate(`/runs/${approval.run_id}`)}
                >
                  {labels.runs.openDetails}
                </Button>
              </Stack>
            </Stack>
          ))}
        </Stack>
      </SurfaceCard>
      <ApprovalDialog
        open={Boolean(selected)}
        approval={selected}
        mode={dialogMode}
        loading={approveGate.isPending || rejectGate.isPending}
        error={error}
        onClose={() => setSelected(null)}
        onConfirm={handleConfirm}
      />
    </Stack>
  );
}
