import path from "node:path";
import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "src"),
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.{test,spec}.{ts,tsx}"],
    pool: "threads",
    poolOptions: {
      threads: {
        singleThread: true,
      },
    },
    coverage: {
      provider: "v8",
      reporter: ["text", "json-summary", "html"],
      thresholds: {
        statements: 55,
        branches: 48,
        functions: 52,
        lines: 57,
      },
      include: ["src/**/*.{ts,tsx}"],
      exclude: [
        "e2e/**",
        "playwright.config.ts",
        "src/api/generated/**",
        "src/main.tsx",
        "src/test/**",
        "**/*.d.ts",
      ],
    },
  },
});
