import { test, expect } from "@playwright/test";

const enabled = process.env.E2E_REAL_BACKEND === "true";

test.describe("real backend smoke", () => {
  test.skip(!enabled, "Set E2E_REAL_BACKEND=true to run against local API");

  test("health and ready endpoints", async ({ request }) => {
    const health = await request.get("http://127.0.0.1:8000/health");
    expect(health.ok()).toBeTruthy();

    const ready = await request.get("http://127.0.0.1:8000/ready");
    expect(ready.ok()).toBeTruthy();
  });
});
