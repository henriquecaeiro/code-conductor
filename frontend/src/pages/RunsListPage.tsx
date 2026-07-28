import {
  Button,
  FormControl,
  InputLabel,
  MenuItem,
  Select,
  Stack,
  TextField,
  Pagination,
  Typography,
} from "@mui/material";
import { useMemo } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { labels } from "@/labels/pt";
import { figmaTokens } from "@/app/theme/figmaTokens";
import { PageHero } from "@/components/figma/PageHero";
import { SurfaceCard } from "@/components/figma/SurfaceCard";
import { FigmaStatusPill } from "@/components/figma/FigmaStatusPill";
import { ResponsiveDataView } from "@/components/common/ResponsiveDataView";
import { ErrorState, EmptyState } from "@/components/feedback/StateViews";
import { TableSkeleton } from "@/components/feedback/Skeletons";
import { PAGE_SIZE, useRunsList } from "@/features/runs/hooks";
import { formatDateTime } from "@/utils/format";
import { abbreviateId } from "@/utils/id";
import type { RunSummary, WorkflowStatus } from "@/types/domain";

const STATUS_OPTIONS: WorkflowStatus[] = [
  "created",
  "running",
  "waiting_approval",
  "completed",
  "failed",
  "cancelled",
  "escalation_required",
];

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

export function RunsListPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  const page = Number(searchParams.get("page") ?? "1");
  const status = (searchParams.get("status") as WorkflowStatus | null) ?? undefined;
  const search = searchParams.get("search") ?? "";

  const filters = { page, pageSize: PAGE_SIZE, status, search };

  const runsQuery = useRunsList(filters);

  const filteredRuns = useMemo(() => {
    const data = runsQuery.data ?? [];

    if (!search.trim()) {
      return data;
    }

    const term = search.toLowerCase();

    return data.filter((run) => run.run_id.toLowerCase().includes(term));
  }, [runsQuery.data, search]);

  const updateParams = (updates: Record<string, string | undefined>) => {
    const next = new URLSearchParams(searchParams);

    for (const [key, value] of Object.entries(updates)) {
      if (value) {
        next.set(key, value);
      } else {
        next.delete(key);
      }
    }

    setSearchParams(next);
  };

  return (
    <Stack spacing={3}>
      <PageHero eyebrow="SESSIONS" title={labels.runs.title} />
      <SurfaceCard>
        <Stack direction={{ xs: "column", md: "row" }} spacing={2} sx={{ mb: 2 }}>
          <TextField
            label={labels.common.search}
            placeholder={labels.runs.searchPlaceholder}
            value={search}
            onChange={(event) =>
              updateParams({ search: event.target.value, page: "1" })
            }
            fullWidth
            sx={{
              "& .MuiOutlinedInput-root": {
                borderRadius: `${figmaTokens.radiusMd}px`,
              },
            }}
          />
          <FormControl sx={{ minWidth: 200 }}>
            <InputLabel id="run-status-filter-label">
              {labels.runs.filterStatus}
            </InputLabel>
            <Select
              labelId="run-status-filter-label"
              label={labels.runs.filterStatus}
              value={status ?? ""}
              onChange={(event) =>
                updateParams({
                  status: event.target.value || undefined,
                  page: "1",
                })
              }
            >
              <MenuItem value="">{labels.runs.allStatuses}</MenuItem>
              {STATUS_OPTIONS.map((option) => (
                <MenuItem key={option} value={option}>
                  {labels.status[option]}
                </MenuItem>
              ))}
            </Select>
          </FormControl>
          <Button onClick={() => runsQuery.refetch()}>{labels.common.refresh}</Button>
        </Stack>
        {runsQuery.isLoading ? <TableSkeleton /> : null}
        {runsQuery.isError ? <ErrorState onRetry={() => runsQuery.refetch()} /> : null}
        {runsQuery.isSuccess && filteredRuns.length === 0 ? (
          <EmptyState message={labels.runs.empty} />
        ) : null}
        {runsQuery.isSuccess && filteredRuns.length > 0 ? (
          <>
            <ResponsiveDataView<RunSummary>
              rows={filteredRuns}
              keyExtractor={(row) => row.run_id}
              onRowClick={(row) => navigate(`/runs/${row.run_id}`)}
              emptyMessage={labels.runs.empty}
              columns={[
                {
                  id: "id",
                  header: labels.runs.runId,
                  mobileLabel: labels.runs.runId,
                  cell: (row) => (
                    <Typography
                      sx={{ color: figmaTokens.textPrimary, fontWeight: 600 }}
                    >
                      {abbreviateId(row.run_id)}
                    </Typography>
                  ),
                },
                {
                  id: "status",
                  header: labels.common.status,
                  cell: (row) => (
                    <FigmaStatusPill
                      label={labels.status[row.status]}
                      variant={statusVariant(row.status)}
                    />
                  ),
                },
                {
                  id: "stage",
                  header: labels.runs.currentStage,
                  cell: (row) => (
                    <Typography
                      variant="caption"
                      sx={{ color: figmaTokens.textSecondary }}
                    >
                      {labels.stage[row.current_stage]}
                    </Typography>
                  ),
                },
                {
                  id: "attempt",
                  header: labels.runs.attempt,
                  cell: (row) => `${row.attempt}/${row.max_attempts}`,
                },
                {
                  id: "created",
                  header: labels.runs.createdAt,
                  cell: (row) => formatDateTime(row.created_at),
                },
                {
                  id: "updated",
                  header: labels.runs.updatedAt,
                  cell: (row) => formatDateTime(row.updated_at),
                },
                {
                  id: "action",
                  header: labels.common.actions,
                  cell: (row) => (
                    <Button
                      size="small"
                      onClick={() => navigate(`/runs/${row.run_id}`)}
                      sx={{ color: figmaTokens.accentCyan }}
                    >
                      Open →
                    </Button>
                  ),
                },
              ]}
            />
            <Pagination
              page={page}
              onChange={(_, value) => updateParams({ page: String(value) })}
              count={Math.max(1, Math.ceil(filteredRuns.length / PAGE_SIZE))}
              sx={{ alignSelf: "center", mt: 2 }}
              aria-label="Paginação de execuções"
            />
          </>
        ) : null}
      </SurfaceCard>
    </Stack>
  );
}
