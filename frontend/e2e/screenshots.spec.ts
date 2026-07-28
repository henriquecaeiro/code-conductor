import { test, expect } from "@playwright/test";
import path from "node:path";

const RUN_ID = "3e115fb3-eada-408a-99e3-6ca205d473d0";
const SCREENSHOT_DIR = path.join(
  process.cwd(),
  "..",
  "docs",
  "screenshots",
  "figma-implementation",
);

async function mockSession(
  page: import("@playwright/test").Page,
  overrides: Record<string, unknown> = {},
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

  const summary = {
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
      await route.fulfill({ json: [summary] });
      return;
    }

    await route.fulfill({ status: 201, json: summary });
  });

  const detail = {
    ...summary,
    user_request: "Corrigir a função add() para somar corretamente",
    task_specification: {
      title: "Corrigir função add()",
      objective: "Garantir que add() soma dois números.",
      context: "Teste unitário falha.",
      constraints: ["Não alterar o teste."],
      acceptance_criteria: [
        {
          criterion_id: "AC-001",
          description: "add(2,3) retorna 5",
          verification: "pytest",
        },
      ],
      out_of_scope: [],
    },
    investigation_report: null,
    implementation_report: null,
    review_report: null,
    final_summary: null,
    pending_approval: {
      approval_id: "9d1f2a3b-4c5d-6e7f-8a9b-0c1d2e3f4a5b",
      approval_type: "specification",
      stage: "product_owner",
      message: "Revise a especificação antes de continuar.",
      artifact_ids: [],
      requested_at: "2026-01-15T10:05:00Z",
    },
    escalation_reason: null,
    last_error: null,
    repository_path: "C:/DEV/sample-repo",
    base_branch: "main",
    task_branch: "task/demo",
    worktree_path: "C:/DEV/sample-repo/.worktrees/demo",
    commit_sha: null,
    ...overrides,
  };

  await page.route(`**/api/v1/runs/${RUN_ID}`, async (route) => {
    await route.fulfill({ json: detail });
  });
  await page.route(`**/api/v1/runs/${RUN_ID}/state`, async (route) => {
    await route.fulfill({
      json: {
        run_id: RUN_ID,
        status: detail.status,
        current_stage: detail.current_stage,
        attempt: 1,
        max_attempts: 3,
        active_step: null,
        steps: [],
        pending_approval: detail.pending_approval,
      },
    });
  });
  await page.route(`**/api/v1/runs/${RUN_ID}/events`, async (route) => {
    await route.fulfill({ json: [] });
  });
  await page.route(`**/api/v1/runs/${RUN_ID}/artifacts`, async (route) => {
    await route.fulfill({ json: [] });
  });
  await page.route(`**/api/v1/runs/${RUN_ID}/approvals`, async (route) => {
    await route.fulfill({
      json: detail.pending_approval
        ? [
            {
              approval_id: "9d1f2a3b-4c5d-6e7f-8a9b-0c1d2e3f4a5b",
              run_id: RUN_ID,
              approval_type: "specification",
              stage: "product_owner",
              status: "pending",
              message: detail.pending_approval.message,
              summary: null,
              risks: [],
              artifact_ids: [],
              requested_at: "2026-01-15T10:05:00Z",
              decided_by: null,
              comment: null,
              decided_at: null,
            },
          ]
        : [],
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

test.describe("figma implementation screenshots", () => {
  test("capture primary desktop screens", async ({ page }) => {
    await mockSession(page);
    await page.setViewportSize({ width: 1440, height: 900 });

    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Painel" })).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "dashboard-desktop.png"),
      fullPage: true,
    });

    await page.goto("/runs");
    await expect(page.getByRole("heading", { name: "Sessões" })).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "sessions-desktop.png"),
      fullPage: true,
    });

    await page.goto("/runs/new");
    await expect(page.getByRole("heading", { name: "Nova sessão" })).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "new-session-desktop.png"),
      fullPage: true,
    });

    await page.getByLabel("Personalizado").click();
    await page.getByText("Configuração dos agentes").click();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "new-session-custom-mode.png"),
      fullPage: true,
    });

    await page.goto(`/runs/${RUN_ID}`);
    await expect(page.getByText("Corrigir a função add()")).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "session-workspace-approval.png"),
      fullPage: true,
    });

    await mockSession(page, {
      status: "running",
      current_stage: "investigation",
      pending_approval: null,
    });
    await page.goto(`/runs/${RUN_ID}`);
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "session-workspace-running.png"),
      fullPage: true,
    });

    await mockSession(page, {
      status: "completed",
      current_stage: "final_summary",
      pending_approval: null,
      final_summary: { summary: "Sessão concluída com sucesso." },
    });
    await page.goto(`/runs/${RUN_ID}`);
    await expect(page.getByText("Sessão concluída")).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "session-workspace-completed.png"),
      fullPage: true,
    });

    await page.goto("/approvals");
    await expect(page.getByRole("heading", { name: "Aprovações" })).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "approvals-desktop.png"),
      fullPage: true,
    });

    await page.goto("/system");
    await expect(page.getByRole("heading", { name: "Sistema" })).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "system-desktop.png"),
      fullPage: true,
    });
  });

  test("capture mobile and dark theme", async ({ page }) => {
    await mockSession(page);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`/runs/${RUN_ID}`);
    await expect(page.getByText("Corrigir a função add()")).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "session-workspace-mobile.png"),
      fullPage: true,
    });

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.evaluate(() => {
      localStorage.setItem("code-conductor-theme", "dark");
    });
    await page.reload();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "dark-theme.png"),
      fullPage: true,
    });
  });
});
