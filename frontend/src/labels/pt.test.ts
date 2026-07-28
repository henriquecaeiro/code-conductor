import { describe, expect, it } from "vitest";
import { labels } from "@/labels/pt";

describe("session terminology", () => {
  it("uses Sessões in navigation labels", () => {
    expect(labels.nav.runs).toBe("Sessões");
    expect(labels.nav.newRun).toBe("Nova sessão");
    expect(labels.runs.title).toBe("Sessões");
    expect(labels.newRun.submit).toBe("Criar sessão");
  });

  it("does not use Seções for runs", () => {
    const serialized = JSON.stringify(labels);
    expect(serialized.includes("Seções")).toBe(false);
  });
});
