import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/api/client";
import { queryKeys } from "@/api/queryKeys";
import type {
  ExecutionConfiguration,
  RunDetail,
  RunExecutionConfiguration,
  RunState,
  RunSummary,
  WorkflowStatus,
} from "@/types/domain";

function throwApiError(error: unknown): void {
  if (error instanceof Error) {
    throw error;
  }

  throw new Error("API request failed");
}

export interface RunListFilters {
  status?: WorkflowStatus;
  search?: string;
  page: number;
  pageSize: number;
}

const PAGE_SIZE = 20;

export function useRunsList(filters: RunListFilters) {
  const offset = (filters.page - 1) * filters.pageSize;

  return useQuery({
    queryKey: queryKeys.runs.list({
      status: filters.status,
      search: filters.search,
      page: filters.page,
    }),
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/v1/runs", {
        params: {
          query: {
            status: filters.status,
            limit: filters.pageSize,
            offset,
          },
        },
      });

      if (error) {
        throwApiError(error);
      }

      return data ?? [];
    },
  });
}

export function useRunDetail(runId: string) {
  return useQuery({
    queryKey: queryKeys.runs.detail(runId),
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/v1/runs/{run_id}", {
        params: { path: { run_id: runId } },
      });

      if (error) {
        throwApiError(error);
      }

      return data as RunDetail;
    },
    enabled: Boolean(runId),
  });
}

export function useRunState(runId: string) {
  return useQuery({
    queryKey: queryKeys.runs.state(runId),
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/v1/runs/{run_id}/state", {
        params: { path: { run_id: runId } },
      });

      if (error) {
        throwApiError(error);
      }

      return data as RunState;
    },
    enabled: Boolean(runId),
  });
}

export function useRunEvents(runId: string) {
  return useQuery({
    queryKey: queryKeys.runs.events(runId),
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/v1/runs/{run_id}/events", {
        params: {
          path: { run_id: runId },
          query: { after: 0, limit: 2000 },
        },
      });

      if (error) {
        throwApiError(error);
      }

      return data ?? [];
    },
    enabled: Boolean(runId),
  });
}

export function useRunArtifacts(runId: string) {
  return useQuery({
    queryKey: queryKeys.runs.artifacts(runId),
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/v1/runs/{run_id}/artifacts", {
        params: { path: { run_id: runId } },
      });

      if (error) {
        throwApiError(error);
      }

      return data ?? [];
    },
    enabled: Boolean(runId),
  });
}

export function useRunApprovals(runId: string) {
  return useQuery({
    queryKey: queryKeys.runs.approvals(runId),
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/v1/runs/{run_id}/approvals", {
        params: { path: { run_id: runId } },
      });

      if (error) {
        throwApiError(error);
      }

      return data ?? [];
    },
    enabled: Boolean(runId),
  });
}

export function useRunUsage(runId: string) {
  return useQuery({
    queryKey: queryKeys.runs.usage(runId),
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/v1/runs/{run_id}/usage", {
        params: { path: { run_id: runId } },
      });

      if (error) {
        throwApiError(error);
      }

      return data;
    },
    enabled: Boolean(runId),
  });
}

export function useCreateRun() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (payload: {
      user_request: string;
      repository_path: string;
      max_attempts: number;
      autostart: boolean;
      execution_configuration: ExecutionConfiguration;
    }) => {
      const { data, error } = await apiClient.POST("/api/v1/runs", {
        body: payload,
      });

      if (error) {
        throwApiError(error);
      }

      return data as RunSummary;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.runs.all() });
    },
  });
}

export function useRunExecutionConfiguration(runId: string) {
  return useQuery({
    queryKey: queryKeys.runs.executionConfiguration(runId),
    queryFn: async () => {
      const { data, error } = await apiClient.GET(
        "/api/v1/runs/{run_id}/execution-configuration",
        { params: { path: { run_id: runId } } },
      );
      if (error) {
        throwApiError(error);
      }
      return data as RunExecutionConfiguration;
    },
    enabled: Boolean(runId),
  });
}

export function useCancelRun(runId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (reason: string) => {
      const { data, error } = await apiClient.POST("/api/v1/runs/{run_id}/cancel", {
        params: { path: { run_id: runId } },
        body: { reason },
      });

      if (error) {
        throwApiError(error);
      }

      return data as RunSummary;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.runs.detail(runId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.runs.state(runId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.runs.all() });
    },
  });
}

export function useUpdateRunExecutionConfiguration(runId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (execution_configuration: ExecutionConfiguration) => {
      const { data, error } = await apiClient.PUT(
        "/api/v1/runs/{run_id}/execution-configuration",
        {
          params: { path: { run_id: runId } },
          body: { execution_configuration },
        },
      );

      if (error) {
        throwApiError(error);
      }

      return data as RunExecutionConfiguration;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.runs.executionConfiguration(runId),
      });
      void queryClient.invalidateQueries({ queryKey: queryKeys.runs.detail(runId) });
    },
  });
}

export function useResumeRun(runId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async () => {
      const { data, error } = await apiClient.POST("/api/v1/runs/{run_id}/resume", {
        params: { path: { run_id: runId } },
      });

      if (error) {
        throwApiError(error);
      }

      return data as RunSummary;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.runs.detail(runId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.runs.state(runId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.runs.all() });
    },
  });
}

export { PAGE_SIZE };
