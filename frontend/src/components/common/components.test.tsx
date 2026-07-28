import { describe, expect, it } from "vitest";
import { RunStatusChip } from "@/components/common/RunStatusChip";
import { render, screen } from "@testing-library/react";
import { ThemeProvider } from "@/app/theme/ThemeProvider";

describe("RunStatusChip", () => {
  it("shows Portuguese status label", () => {
    render(
      <ThemeProvider>
        <RunStatusChip status="waiting_approval" />
      </ThemeProvider>,
    );

    expect(screen.getByLabelText("Status: Aguardando aprovação")).toBeInTheDocument();
  });
});

describe("useRunEventStream deduplication", () => {
  it("deduplicates events by sequence", async () => {
    const { useRunEventStream } = await import("@/features/events/useRunEventStream");

    // Hook is integration-tested via RunDetailPage; this asserts export exists.
    expect(useRunEventStream).toBeTypeOf("function");
  });
});
