import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/api/client";
import { queryKeys } from "@/api/queryKeys";
import type { ApprovalView, RunSummary } from "@/types/domain";

function throwApiError(error: unknown): void {
  if (error instanceof Error) {
    throw error;
  }

  throw new Error("API request failed");
}

export function useApprovalDetail(approvalId: string) {
  return useQuery({
    queryKey: queryKeys.approvals.detail(approvalId),
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/v1/approvals/{approval_id}", {
        params: { path: { approval_id: approvalId } },
      });

      if (error) {
        throwApiError(error);
      }

      return data as ApprovalView;
    },
    enabled: Boolean(approvalId),
  });
}

export function useApproveGate() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (payload: {
      approvalId: string;
      runId: string;
      decided_by: string;
      comment?: string;
    }) => {
      const { data, error } = await apiClient.POST(
        "/api/v1/approvals/{approval_id}/approve",
        {
          params: { path: { approval_id: payload.approvalId } },
          body: {
            decided_by: payload.decided_by,
            comment: payload.comment,
          },
        },
      );

      if (error) {
        throwApiError(error);
      }

      return data as RunSummary;
    },
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.approvals.detail(variables.approvalId),
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.runs.approvals(variables.runId),
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.runs.detail(variables.runId),
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.runs.state(variables.runId),
      });
      void queryClient.invalidateQueries({ queryKey: queryKeys.runs.all() });
    },
  });
}

export function useRejectGate() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (payload: {
      approvalId: string;
      runId: string;
      decided_by: string;
      comment?: string;
    }) => {
      const { data, error } = await apiClient.POST(
        "/api/v1/approvals/{approval_id}/reject",
        {
          params: { path: { approval_id: payload.approvalId } },
          body: {
            decided_by: payload.decided_by,
            comment: payload.comment,
          },
        },
      );

      if (error) {
        throwApiError(error);
      }

      return data as RunSummary;
    },
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.approvals.detail(variables.approvalId),
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.runs.approvals(variables.runId),
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.runs.detail(variables.runId),
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.runs.state(variables.runId),
      });
      void queryClient.invalidateQueries({ queryKey: queryKeys.runs.all() });
    },
  });
}
