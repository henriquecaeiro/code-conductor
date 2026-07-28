import {
  Stack,
  Button,
  FormControl,
  InputLabel,
  MenuItem,
  Select,
} from "@mui/material";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { labels } from "@/labels/pt";
import { PageHeader } from "@/components/layout/PageHeader";
import { ApprovalCard } from "@/components/common/ApprovalCard";
import { ApprovalDialog } from "@/components/common/ApprovalDialog";
import { ErrorState, EmptyState } from "@/components/feedback/StateViews";
import { TableSkeleton } from "@/components/feedback/Skeletons";
import { useApproveGate, useRejectGate } from "@/features/approvals/hooks";
import { useRunsList } from "@/features/runs/hooks";
import { useRunApprovals } from "@/features/runs/hooks";
import { ApiError } from "@/api/client";
import type { ApprovalView } from "@/types/domain";

export function ApprovalsPage() {
  const navigate = useNavigate();
  const runsQuery = useRunsList({ page: 1, pageSize: 100 });
  const [filter, setFilter] = useState<"pending" | "all">("pending");
  const [selected, setSelected] = useState<ApprovalView | null>(null);
  const [dialogMode, setDialogMode] = useState<"approve" | "reject">("approve");
  const [error, setError] = useState<string | null>(null);

  const approveGate = useApproveGate();
  const rejectGate = useRejectGate();

  const pendingRunIds = useMemo(
    () =>
      (runsQuery.data ?? [])
        .filter((run) => run.status === "waiting_approval")
        .map((run) => run.run_id),
    [runsQuery.data],
  );

  const firstPendingRunId = pendingRunIds[0];

  const approvalsQuery = useRunApprovals(firstPendingRunId ?? "");

  const allApprovals = useMemo(() => {
    if (!approvalsQuery.data) {
      return [];
    }

    return approvalsQuery.data.filter((approval) => {
      if (filter === "pending") {
        return approval.status === "pending";
      }

      return true;
    });
  }, [approvalsQuery.data, filter]);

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
      runsQuery.refetch();
      approvalsQuery.refetch();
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
      <PageHeader
        title={labels.approvals.title}
        breadcrumbs={[
          { label: labels.nav.dashboard, to: "/" },
          { label: labels.approvals.title },
        ]}
      />
      <FormControl sx={{ minWidth: 200 }}>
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
      {runsQuery.isLoading || approvalsQuery.isLoading ? <TableSkeleton /> : null}
      {runsQuery.isError ? <ErrorState onRetry={() => runsQuery.refetch()} /> : null}
      {allApprovals.length === 0 && !runsQuery.isLoading ? (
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
                color="success"
                onClick={() => openDialog(approval, "approve")}
              >
                {labels.approvals.approve}
              </Button>
              <Button
                size="small"
                color="error"
                onClick={() => openDialog(approval, "reject")}
              >
                {labels.approvals.reject}
              </Button>
              <Button size="small" onClick={() => navigate(`/runs/${approval.run_id}`)}>
                {labels.runs.openDetails}
              </Button>
            </Stack>
          </Stack>
        ))}
      </Stack>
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
