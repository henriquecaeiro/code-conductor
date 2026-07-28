import { test, expect } from "@playwright/test";

const RUN_ID = "3e115fb3-eada-408a-99e3-6ca205d473d0";
const APPROVAL_ID = "9d1f2a3b-4c5d-6e7f-8a9b-0c1d2e3f4a5b";

const taskSpecification = {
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

async function mockApi(
  page: import("@playwright/test").Page,
  detailOverrides: Record<string, unknown> = {},
) {
  await page.route("**/health", async (route) => {
    await route.fulfill({ json: { status: "ok" } });
  });
  await page.route("**/ready", async (route) => {
    await route.fulfill({
      json: {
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
      },
    });
  });
  await page.route("**/api/v1/runtime/catalog", async (route) => {
    await route.fulfill({
      json: {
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
        recommended_profiles: {},
      },
    });
  });

  const runSummary = {
    run_id: RUN_ID,
    status: "waiting_approval",
    current_stage: "product_owner",
    attempt: 1,
    max_attempts: 3,
    created_at: "2026-01-15T10:00:00Z",
    updated_at: "2026-01-15T10:05:00Z",
  };

  await page.route("**/api/v1/runs", async (route) => {
    if (route.request().method() === "GET") {
      await route.fulfill({ json: [runSummary] });
      return;
    }

    await route.fulfill({ status: 201, json: { ...runSummary, status: "running" } });
  });

  const runDetail = {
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
      stage_profiles: [],
    },
    ...detailOverrides,
  };

  await page.route(`**/api/v1/runs/${RUN_ID}`, async (route) => {
    await route.fulfill({ json: runDetail });
  });
  await page.route(`**/api/v1/runs/${RUN_ID}/state`, async (route) => {
    await route.fulfill({
      json: {
        run_id: RUN_ID,
        status: runDetail.status,
        current_stage: runDetail.current_stage,
        attempt: 1,
        max_attempts: 3,
        active_step: null,
        steps: [],
        pending_approval: runDetail.pending_approval,
      },
    });
  });
  await page.route(`**/api/v1/runs/${RUN_ID}/events`, async (route) => {
    await route.fulfill({
      json: [
        {
          sequence: 1,
          event_id: "11111111-1111-1111-1111-111111111111",
          event_type: "run_created",
          stage: "product_owner",
          agent_role: null,
          message: "Sessão criada.",
          data: {},
          artifact_ids: [],
          occurred_at: "2026-01-15T10:00:00Z",
        },
      ],
    });
  });
  await page.route(`**/api/v1/runs/${RUN_ID}/artifacts`, async (route) => {
    await route.fulfill({ json: [] });
  });
  await page.route(`**/api/v1/runs/${RUN_ID}/approvals`, async (route) => {
    await route.fulfill({
      json: [
        {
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
        },
      ],
    });
  });
  await page.route(`**/api/v1/runs/${RUN_ID}/usage`, async (route) => {
    await route.fulfill({
      json: {
        run_id: RUN_ID,
        provider_calls: 1,
        premium_calls: 0,
        failures: 0,
        maximum_provider_calls: 12,
        maximum_premium_calls: 1,
        total_input_tokens: 100,
        total_output_tokens: 50,
        total_duration_ms: 1000,
        total_cost_usd: null,
        entries: [],
      },
    });
  });
}

test.describe("frontend workflow", () => {
  async function selectOption(
    page: import("@playwright/test").Page,
    index: number,
    label: string,
  ) {
    await page.getByRole("combobox").nth(index).click();
    await page.getByRole("option", { name: label, exact: false }).click();
  }

  test("dashboard loads and navigates to new session", async ({ page }, testInfo) => {
    await mockApi(page);

    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Painel" })).toBeVisible();

    if (testInfo.project.name === "mobile") {
      await page.getByRole("button", { name: "Abrir menu" }).click();
      await page.getByRole("link", { name: "Sessões" }).click();
      await page.getByRole("button", { name: "Nova sessão" }).click();
    } else {
      await page.getByRole("button", { name: "Nova sessão" }).click();
    }

    await expect(page.getByRole("heading", { name: "Nova sessão" })).toBeVisible();
  });

  test("session detail shows chat and workflow graph", async ({ page }) => {
    await mockApi(page);

    await page.goto(`/runs/${RUN_ID}`);

    await expect(page.getByText("add() subtrai em vez de somar")).toBeVisible();
    await expect(page.getByRole("group", { name: "Grafo do workflow" })).toBeVisible();
    await expect(
      page.getByText("Garantir que add() soma dois números corretamente."),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Aprovar e continuar" }),
    ).toBeVisible();
  });

  test("custom runtime configuration persists into workspace", async ({
    page,
  }, testInfo) => {
    await mockApi(page, {
      execution_configuration: {
        mode: "custom",
        stage_profiles: [
          {
            stage: "product_owner",
            mode: "custom",
            requested_provider: "cursor",
            requested_model: "composer-2.5",
            requested_effort: "automatic",
            effective_provider: "cursor",
            effective_model: "composer-2.5",
            effective_effort: "automatic",
          },
        ],
      },
    });

    await page.goto("/runs/new");
    await page.getByText("Configuração dos agentes").click();
    await page.getByLabel("Personalizado").click();

    await selectOption(page, 0, "cursor");
    await selectOption(page, 1, "Composer 2.5");
    await selectOption(page, 3, "codex");
    await selectOption(page, 4, "GPT-5.5");
    await selectOption(page, 5, "Médio");
    await selectOption(page, 6, "codex");
    await selectOption(page, 7, "GPT-5.5");
    await selectOption(page, 8, "Médio");

    await page.getByRole("combobox").nth(9).click();
    await expect(page.getByRole("option", { name: /codex/ })).toBeDisabled();
    await page.getByRole("option", { name: /cursor/ }).click();
    await selectOption(page, 10, "Composer 2.5");

    await page
      .getByLabel("Resumo final herda a configuração do Product Owner")
      .uncheck();
    await selectOption(page, 12, "cursor");
    await selectOption(page, 13, "Composer 2.5");

    await page.getByLabel("Solicitação").fill("Corrigir configuração de runtime");
    await page.getByLabel("Caminho do repositório").fill("C:/DEV/sample-repo");
    await page.getByRole("button", { name: "Criar sessão" }).click();

    if (testInfo.project.name === "mobile") {
      await page.getByRole("button", { name: "Abrir inspector" }).click();
    }
    await expect(
      page.getByRole("button", { name: "Configuração da sessão" }).last(),
    ).toBeVisible();
    await expect(
      page.getByText(/Product Owner: cursor \/ composer-2.5/).last(),
    ).toBeVisible();
  });

  test("404 page", async ({ page }) => {
    await page.goto("/unknown-route");
    await expect(
      page.getByRole("heading", { name: "Página não encontrada" }),
    ).toBeVisible();
  });
});
