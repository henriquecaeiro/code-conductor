import { test, expect } from "@playwright/test";

test.describe("frontend workflow", () => {
  test("dashboard loads and navigates to new run", async ({ page }, testInfo) => {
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
    await page.route("**/api/v1/runs", async (route) => {
      if (route.request().method() === "GET") {
        await route.fulfill({
          json: [
            {
              run_id: "3e115fb3-eada-408a-99e3-6ca205d473d0",
              status: "waiting_approval",
              current_stage: "product_owner",
              attempt: 1,
              max_attempts: 3,
              created_at: "2026-01-15T10:00:00Z",
              updated_at: "2026-01-15T10:05:00Z",
            },
          ],
        });
        return;
      }

      await route.fulfill({
        status: 201,
        json: {
          run_id: "3e115fb3-eada-408a-99e3-6ca205d473d0",
          status: "running",
          current_stage: "product_owner",
          attempt: 1,
          max_attempts: 3,
          created_at: "2026-01-15T10:00:00Z",
          updated_at: "2026-01-15T10:05:00Z",
        },
      });
    });

    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Painel" })).toBeVisible();

    if (testInfo.project.name === "mobile") {
      await page.getByRole("button", { name: "Abrir menu" }).click();
      await page.getByRole("link", { name: "Nova execução" }).click();
    } else {
      await page.getByRole("button", { name: "Nova execução" }).click();
    }

    await expect(page.getByRole("heading", { name: "Nova execução" })).toBeVisible();
  });

  test("404 page", async ({ page }) => {
    await page.goto("/unknown-route");
    await expect(
      page.getByRole("heading", { name: "Página não encontrada" }),
    ).toBeVisible();
  });
});
