import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/api/client";
import { queryKeys } from "@/api/queryKeys";

function throwApiError(error: unknown): void {
  if (error instanceof Error) {
    throw error;
  }

  throw new Error("API request failed");
}

export function useReadiness() {
  return useQuery({
    queryKey: queryKeys.system.readiness(),
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/ready");

      if (error) {
        throwApiError(error);
      }

      return data;
    },
    staleTime: 60_000,
  });
}

export function useHealth() {
  return useQuery({
    queryKey: queryKeys.system.health(),
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/health");

      if (error) {
        throwApiError(error);
      }

      return data;
    },
    staleTime: 30_000,
  });
}
