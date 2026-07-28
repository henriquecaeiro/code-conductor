import { Box, Button, Grid, Stack, Typography } from "@mui/material";
import { useNavigate } from "react-router-dom";
import { labels } from "@/labels/pt";
import { figmaTokens } from "@/app/theme/figmaTokens";
import { PageHero } from "@/components/figma/PageHero";
import { MetricCard } from "@/components/figma/MetricCard";
import { SurfaceCard } from "@/components/figma/SurfaceCard";
import { ExecutionPulseChart } from "@/components/figma/ExecutionPulseChart";
import { PriorityQueueCard } from "@/components/figma/PriorityQueueCard";
import { FigmaStatusPill } from "@/components/figma/FigmaStatusPill";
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

function statusVariant(status: WorkflowStatus) {
  switch (status) {
    case "waiting_approval":
      return "warning" as const;
    case "completed":
      return "success" as const;
    case "running":
      return "info" as const;
    default:
      return "default" as const;
  }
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
  const recent = runs.slice(0, 6);
  const priorityRuns = runs
    .filter((run) => run.status === "waiting_approval" || run.status === "running")
    .slice(0, 4);
  const providerHealth =
    readinessQuery.data?.status === "ready"
      ? labels.system.ready
      : labels.system.degraded;

  return (
    <Stack spacing={3}>
      <PageHero eyebrow="CONTROL ROOM" title={labels.dashboard.title} />
      <Grid container spacing={2}>
        <Grid size={{ xs: 6, md: 3 }}>
          <MetricCard
            label={labels.dashboard.inProgress}
            value={countByStatus(runs, "running")}
            tone="purple"
          />
        </Grid>
        <Grid size={{ xs: 6, md: 3 }}>
          <MetricCard
            label={labels.dashboard.waitingApproval}
            value={countByStatus(runs, "waiting_approval")}
            tone="orange"
          />
        </Grid>
        <Grid size={{ xs: 6, md: 3 }}>
          <MetricCard
            label={labels.dashboard.completed}
            value={countByStatus(runs, "completed")}
            tone="green"
            hint={labels.dashboard.totalRuns}
          />
        </Grid>
        <Grid size={{ xs: 6, md: 3 }}>
          <MetricCard
            label={labels.dashboard.backendHealth}
            value={providerHealth}
            tone="cyan"
            hint={`${labels.dashboard.providersHealth}: ${readinessQuery.data?.providers.length ?? 0}`}
          />
        </Grid>
      </Grid>
      <Grid container spacing={2}>
        <Grid size={{ xs: 12, lg: 7 }}>
          <SurfaceCard title="Execution pulse" subtitle="Weekly session activity">
            <ExecutionPulseChart runs={runs} />
          </SurfaceCard>
        </Grid>
        <Grid size={{ xs: 12, lg: 5 }}>
          <SurfaceCard title="Priority queue" subtitle="Sessions needing attention">
            {priorityRuns.length === 0 ? (
              <Typography variant="body2" sx={{ color: figmaTokens.textSecondary }}>
                {labels.approvals.empty}
              </Typography>
            ) : (
              <Stack spacing={1.5}>
                {priorityRuns.map((run) => (
                  <PriorityQueueCard
                    key={run.run_id}
                    run={run}
                    onOpen={() => navigate(`/runs/${run.run_id}`)}
                  />
                ))}
              </Stack>
            )}
          </SurfaceCard>
        </Grid>
      </Grid>
      <SurfaceCard title={labels.dashboard.recentRuns}>
        {recent.length === 0 ? (
          <Typography variant="body2" sx={{ color: figmaTokens.textSecondary }}>
            {labels.dashboard.emptyRuns}
          </Typography>
        ) : (
          <Box sx={{ display: "grid", gap: 1 }}>
            {recent.map((run) => (
              <Box
                key={run.run_id}
                sx={{
                  display: "grid",
                  gridTemplateColumns: { xs: "1fr", md: "1.2fr 1fr 1fr auto" },
                  gap: 1,
                  alignItems: "center",
                  py: 1,
                  borderBottom: 1,
                  borderColor: figmaTokens.border,
                }}
              >
                <Typography sx={{ color: figmaTokens.textPrimary, fontWeight: 600 }}>
                  {abbreviateId(run.run_id)}
                </Typography>
                <FigmaStatusPill
                  label={labels.status[run.status]}
                  variant={statusVariant(run.status)}
                />
                <Typography variant="caption" sx={{ color: figmaTokens.textSecondary }}>
                  {formatDateTime(run.updated_at)}
                </Typography>
                <Button
                  onClick={() => navigate(`/runs/${run.run_id}`)}
                  sx={{
                    color: figmaTokens.accentCyan,
                    fontWeight: 600,
                    fontSize: "0.75rem",
                    justifySelf: { xs: "start", md: "end" },
                  }}
                >
                  Open →
                </Button>
              </Box>
            ))}
          </Box>
        )}
      </SurfaceCard>
      <SurfaceCard title={labels.dashboard.pendingApprovals}>
        {countByStatus(runs, "waiting_approval") === 0 ? (
          <Typography variant="body2" sx={{ color: figmaTokens.textSecondary }}>
            {labels.approvals.empty}
          </Typography>
        ) : (
          <Stack spacing={1}>
            {runs
              .filter((run) => run.status === "waiting_approval")
              .map((run) => (
                <Button
                  key={run.run_id}
                  onClick={() => navigate(`/runs/${run.run_id}`)}
                  sx={{ color: figmaTokens.accentCyan, textAlign: "left" }}
                >
                  {abbreviateId(run.run_id)} — {labels.status.waiting_approval}
                </Button>
              ))}
          </Stack>
        )}
      </SurfaceCard>
    </Stack>
  );
}
