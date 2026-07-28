import { useQueries } from "@tanstack/react-query";
import { apiClient } from "@/api/client";
import { queryKeys } from "@/api/queryKeys";
import { useRunsList } from "@/features/runs/hooks";
import type { ApprovalView } from "@/types/domain";

const MAX_PENDING_RUNS = 20;

function throwApiError(error: unknown): void {
  if (error instanceof Error) {
    throw error;
  }

  throw new Error("API request failed");
}

export function usePendingApprovalsAcrossRuns() {
  const runsQuery = useRunsList({
    page: 1,
    pageSize: MAX_PENDING_RUNS,
    status: "waiting_approval",
  });

  const pendingRunIds = (runsQuery.data ?? [])
    .map((run) => run.run_id)
    .slice(0, MAX_PENDING_RUNS);

  const approvalQueries = useQueries({
    queries: pendingRunIds.map((runId) => ({
      queryKey: queryKeys.runs.approvals(runId),
      queryFn: async () => {
        const { data, error } = await apiClient.GET("/api/v1/runs/{run_id}/approvals", {
          params: { path: { run_id: runId } },
        });

        if (error) {
          throwApiError(error);
        }

        return (data ?? []) as ApprovalView[];
      },
      enabled: Boolean(runId),
      staleTime: 10_000,
    })),
  });

  const approvals: ApprovalView[] = [];
  let partialError = false;

  for (const query of approvalQueries) {
    if (query.isError) {
      partialError = true;
      continue;
    }

    if (query.data) {
      for (const approval of query.data) {
        if (approval.status === "pending") {
          approvals.push(approval);
        }
      }
    }
  }

  const isLoading =
    runsQuery.isLoading ||
    approvalQueries.some((query) => query.isLoading && query.fetchStatus !== "idle");

  return {
    approvals,
    isLoading,
    isError: runsQuery.isError,
    partialError,
    refetch: () => {
      runsQuery.refetch();
      for (const query of approvalQueries) {
        query.refetch();
      }
    },
  };
}
