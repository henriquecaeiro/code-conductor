import { describe, expect, it } from "vitest";
import {
  formatBytes,
  formatCostUsd,
  formatDateTime,
  formatDurationMs,
} from "@/utils/format";

describe("format utils", () => {
  it("formats dates in pt-BR", () => {
    expect(formatDateTime("2026-01-15T10:00:00Z")).toMatch(/15\/01\/2026/);
  });

  it("formats bytes and duration", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatDurationMs(65000)).toBe("1m 5s");
  });

  it("formats known cost and empty unknown cost", () => {
    expect(formatCostUsd(1.5)).toContain("1,50");
    expect(formatCostUsd(null)).toBe("");
  });
});
