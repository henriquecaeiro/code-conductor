import { Grid, Paper, Stack, Typography, Button } from "@mui/material";
import { useNavigate } from "react-router-dom";
import { labels } from "@/labels/pt";
import { PageHeader } from "@/components/layout/PageHeader";
import { RunStatusChip } from "@/components/common/RunStatusChip";
import { WorkflowStageChip } from "@/components/common/WorkflowStageChip";
import { ErrorState } from "@/components/feedback/StateViews";
import { PageSkeleton } from "@/components/feedback/Skeletons";
import { useRunsList } from "@/features/runs/hooks";
import { useReadiness } from "@/features/system/hooks";
import { formatDateTime } from "@/utils/format";
import { abbreviateId } from "@/utils/id";
import type { RunSummary, WorkflowStatus } from "@/types/domain";

function countByStatus(runs: RunSummary[], status: WorkflowStatus) {
  return runs.filter((run) => run.status === status).length;
}

export function DashboardPage() {
  const navigate = useNavigate();
  const runsQuery = useRunsList({ page: 1, pageSize: 100 });
  const readinessQuery = useReadiness();

  if (runsQuery.isLoading || readinessQuery.isLoading) {
    return <PageSkeleton />;
  }

  if (runsQuery.isError) {
    return <ErrorState onRetry={() => runsQuery.refetch()} />;
  }

  const runs = runsQuery.data ?? [];
  const recent = runs.slice(0, 8);
  const pendingApprovals = runs.filter((run) => run.status === "waiting_approval");

  return (
    <Stack spacing={3}>
      <PageHeader
        title={labels.dashboard.title}
        actions={
          <Button variant="contained" onClick={() => navigate("/runs/new")}>
            {labels.nav.newRun}
          </Button>
        }
      />
      <Grid container spacing={2}>
        <Grid size={{ xs: 6, sm: 4, md: 2 }}>
          <MetricCard label={labels.dashboard.totalRuns} value={runs.length} />
        </Grid>
        <Grid size={{ xs: 6, sm: 4, md: 2 }}>
          <MetricCard
            label={labels.dashboard.inProgress}
            value={countByStatus(runs, "running")}
          />
        </Grid>
        <Grid size={{ xs: 6, sm: 4, md: 2 }}>
          <MetricCard
            label={labels.dashboard.waitingApproval}
            value={countByStatus(runs, "waiting_approval")}
          />
        </Grid>
        <Grid size={{ xs: 6, sm: 4, md: 2 }}>
          <MetricCard
            label={labels.dashboard.completed}
            value={countByStatus(runs, "completed")}
          />
        </Grid>
        <Grid size={{ xs: 6, sm: 4, md: 2 }}>
          <MetricCard
            label={labels.dashboard.failed}
            value={countByStatus(runs, "failed")}
          />
        </Grid>
        <Grid size={{ xs: 6, sm: 4, md: 2 }}>
          <MetricCard
            label={labels.dashboard.backendHealth}
            value={readinessQuery.data?.status ?? "—"}
          />
        </Grid>
      </Grid>
      <Paper sx={{ p: 2 }}>
        <Typography variant="h2" gutterBottom>
          {labels.dashboard.recentRuns}
        </Typography>
        {recent.length === 0 ? (
          <Typography variant="body2" color="text.secondary">
            {labels.dashboard.emptyRuns}
          </Typography>
        ) : (
          <Stack spacing={1}>
            {recent.map((run) => (
              <Stack
                key={run.run_id}
                direction="row"
                spacing={1}
                sx={{ flexWrap: "wrap", alignItems: "center" }}
              >
                <Button size="small" onClick={() => navigate(`/runs/${run.run_id}`)}>
                  {abbreviateId(run.run_id)}
                </Button>
                <RunStatusChip status={run.status} />
                <WorkflowStageChip stage={run.current_stage} />
                <Typography variant="caption" color="text.secondary">
                  {formatDateTime(run.updated_at)}
                </Typography>
              </Stack>
            ))}
          </Stack>
        )}
      </Paper>
      <Paper sx={{ p: 2 }}>
        <Typography variant="h2" gutterBottom>
          {labels.dashboard.pendingApprovals}
        </Typography>
        {pendingApprovals.length === 0 ? (
          <Typography variant="body2" color="text.secondary">
            {labels.approvals.empty}
          </Typography>
        ) : (
          <Stack spacing={1}>
            {pendingApprovals.map((run) => (
              <Button key={run.run_id} onClick={() => navigate(`/runs/${run.run_id}`)}>
                {abbreviateId(run.run_id)} — {labels.status.waiting_approval}
              </Button>
            ))}
          </Stack>
        )}
      </Paper>
    </Stack>
  );
}

function MetricCard({ label, value }: { label: string; value: string | number }) {
  return (
    <Paper sx={{ p: 2, height: "100%" }}>
      <Typography variant="caption" color="text.secondary">
        {label}
      </Typography>
      <Typography variant="h2">{value}</Typography>
    </Paper>
  );
}
