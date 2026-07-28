import type {
  ApprovalView,
  EventView,
  RunDetail,
  RunSummary,
  UsageReport,
} from "@/types/domain";

export const RUN_ID = "3e115fb3-eada-408a-99e3-6ca205d473d0";
export const APPROVAL_ID = "9d1f2a3b-4c5d-6e7f-8a9b-0c1d2e3f4a5b";

export const runSummary: RunSummary = {
  run_id: RUN_ID,
  status: "waiting_approval",
  current_stage: "product_owner",
  attempt: 1,
  max_attempts: 3,
  created_at: "2026-01-15T10:00:00Z",
  updated_at: "2026-01-15T10:05:00Z",
};

export const taskSpecification = {
  title: "Corrigir função add()",
  objective: "Garantir que add() soma dois números corretamente.",
  context: "Teste unitário falha ao validar soma.",
  constraints: ["Não alterar o teste existente."],
  acceptance_criteria: [
    {
      criterion_id: "AC-001",
      description: "add(2,3) retorna 5",
      verification: "pytest tests/test_math.py",
    },
  ],
  out_of_scope: ["Refatoração geral do módulo."],
};

export const runDetail: RunDetail = {
  ...runSummary,
  user_request: "add() subtrai em vez de somar",
  task_specification: taskSpecification,
  investigation_report: null,
  implementation_report: null,
  review_report: null,
  final_summary: null,
  pending_approval: {
    approval_id: APPROVAL_ID,
    approval_type: "specification",
    stage: "product_owner",
    message: "Aprovar especificação antes da investigação.",
    artifact_ids: ["artifact-spec-001"],
    requested_at: "2026-01-15T10:05:00Z",
  },
  escalation_reason: null,
  last_error: null,
  repository_path: "C:/DEV/sample-repo",
  base_branch: "main",
  task_branch: "task/fix-add",
  worktree_path: "C:/DEV/sample-repo/.worktrees/fix-add",
  commit_sha: null,
  execution_configuration: {
    mode: "automatic",
    stage_profiles: [
      {
        stage: "product_owner",
        mode: "automatic",
        requested_provider: null,
        requested_model: null,
        requested_effort: "automatic",
        effective_provider: "cursor",
        effective_model: "composer-2.5",
        effective_effort: "automatic",
      },
    ],
  },
};

export const events: EventView[] = [
  {
    sequence: 1,
    event_id: "11111111-1111-1111-1111-111111111111",
    event_type: "run_created",
    stage: "product_owner",
    agent_role: null,
    message: "Execução criada.",
    data: {},
    artifact_ids: [],
    occurred_at: "2026-01-15T10:00:00Z",
  },
  {
    sequence: 2,
    event_id: "22222222-2222-2222-2222-222222222222",
    event_type: "approval_required",
    stage: "product_owner",
    agent_role: null,
    message: "Aprovação necessária.",
    data: { approval_id: APPROVAL_ID },
    artifact_ids: [],
    occurred_at: "2026-01-15T10:05:00Z",
  },
];

export const approval: ApprovalView = {
  approval_id: APPROVAL_ID,
  run_id: RUN_ID,
  approval_type: "specification",
  stage: "product_owner",
  status: "pending",
  message: "Aprovar especificação antes da investigação.",
  summary: null,
  risks: [],
  artifact_ids: ["artifact-spec-001"],
  requested_at: "2026-01-15T10:05:00Z",
  decided_by: null,
  comment: null,
  decided_at: null,
};

export const usageReport: UsageReport = {
  run_id: RUN_ID,
  provider_calls: 2,
  premium_calls: 0,
  failures: 0,
  maximum_provider_calls: 12,
  maximum_premium_calls: 1,
  total_input_tokens: 1200,
  total_output_tokens: 400,
  total_duration_ms: 45000,
  total_cost_usd: null,
  entries: [
    {
      provider: "mock",
      model: "mock-fast",
      tier: "fast",
      succeeded: true,
      duration_ms: 22000,
      input_tokens: 600,
      output_tokens: 200,
      cost_usd: null,
      execution_mode: "automatic",
      requested_effort: "automatic",
      effective_effort: "automatic",
    },
  ],
};

export const readiness = {
  status: "ready",
  database: true,
  providers: [
    {
      provider: "mock",
      installed: true,
      authenticated: true,
      version: "0.1.0",
      available_models: ["mock-fast"],
      limitations: [],
    },
  ],
};

export const runtimeCatalog = {
  providers: [
    {
      provider: "cursor",
      enabled: true,
      installed: true,
      authenticated: true,
      models: [
        {
          id: "composer-2.5",
          label: "Composer 2.5",
          supported_efforts: ["automatic"],
          default_effort: "automatic",
        },
      ],
      limitations: [],
    },
    {
      provider: "codex",
      enabled: true,
      installed: true,
      authenticated: true,
      models: [
        {
          id: "gpt-5.5",
          label: "GPT-5.5",
          supported_efforts: ["automatic", "medium"],
          default_effort: "medium",
        },
      ],
      limitations: [],
    },
  ],
  recommended_profiles: {
    product_owner: {
      provider: "cursor",
      model: "composer-2.5",
      reasoning_effort: "automatic",
    },
    investigation: {
      provider: "codex",
      model: "gpt-5.5",
      reasoning_effort: "medium",
    },
  },
};
