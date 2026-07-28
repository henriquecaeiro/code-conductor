import { describe, expect, it } from "vitest";
import {
  groupOperationalEventsByStage,
  isOperationalEvent,
  summarizeOperationalEvents,
} from "@/features/session/operationalEvents";
import { events } from "@/test/fixtures";

describe("operationalEvents", () => {
  it("detects operational event types", () => {
    expect(isOperationalEvent({ ...events[0], event_type: "provider_selected" })).toBe(
      true,
    );
    expect(isOperationalEvent(events[0])).toBe(false);
  });

  it("groups events by stage and summarizes activity", () => {
    const operational = [
      {
        ...events[0],
        event_type: "provider_selected",
        stage: "product_owner" as const,
        data: { provider: "mock" },
      },
      {
        ...events[0],
        sequence: 3,
        event_type: "model_selected",
        stage: "product_owner" as const,
        data: { model: "mock-fast" },
      },
    ];

    const grouped = groupOperationalEventsByStage(operational);
    expect(grouped.get("product_owner")?.length).toBe(2);

    const summary = summarizeOperationalEvents(operational);
    expect(summary.some((line) => line.includes("Provider"))).toBe(true);
    expect(summary.some((line) => line.includes("Modelo"))).toBe(true);
  });
});
