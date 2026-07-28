export const queryKeys = {
  system: {
    readiness: () => ["system", "readiness"] as const,
    health: () => ["system", "health"] as const,
    runtimeCatalog: () => ["system", "runtime-catalog"] as const,
  },
  runs: {
    all: () => ["runs"] as const,
    list: (filters: { status?: string; search?: string; page: number }) =>
      ["runs", "list", filters] as const,
    detail: (runId: string) => ["runs", "detail", runId] as const,
    state: (runId: string) => ["runs", "state", runId] as const,
    events: (runId: string) => ["runs", "events", runId] as const,
    artifacts: (runId: string) => ["runs", "artifacts", runId] as const,
    approvals: (runId: string) => ["runs", "approvals", runId] as const,
    usage: (runId: string) => ["runs", "usage", runId] as const,
    executionConfiguration: (runId: string) =>
      ["runs", "execution-configuration", runId] as const,
  },
  approvals: {
    detail: (approvalId: string) => ["approvals", "detail", approvalId] as const,
    pending: () => ["approvals", "pending"] as const,
  },
};
