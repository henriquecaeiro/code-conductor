import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, afterEach, vi } from "vitest";
import { ThemeProvider } from "@/app/theme/ThemeProvider";
import { RunDetailPage } from "@/pages/RunDetailPage";
import { RUN_ID } from "@/test/fixtures";
import { server } from "@/test/msw/server";
import { approvalAlreadyDecidedHandler } from "@/test/msw/handlers";
import { labels } from "@/labels/pt";

class MockEventSource {
  url: string;
  onopen: ((event: Event) => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;

  constructor(url: string) {
    this.url = url;
  }

  close() {
    // noop
  }

  addEventListener() {
    // noop
  }
}

beforeEach(() => {
  vi.stubGlobal("EventSource", MockEventSource);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function renderRunDetail() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <MemoryRouter initialEntries={[`/runs/${RUN_ID}`]}>
          <Routes>
            <Route path="/runs/:runId" element={<RunDetailPage />} />
          </Routes>
        </MemoryRouter>
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("RunDetailPage", () => {
  it("shows workflow graph and specification in session chat", async () => {
    renderRunDetail();

    await waitFor(() => {
      expect(screen.getAllByText("Corrigir função add()").length).toBeGreaterThan(0);
    });
    expect(
      screen.getByRole("group", { name: labels.runDetail.workflowGraph }),
    ).toBeInTheDocument();
    expect(screen.getByText("add() subtrai em vez de somar")).toBeInTheDocument();
    expect(
      screen.getByText("Garantir que add() soma dois números corretamente."),
    ).toBeInTheDocument();
    expect(screen.getByText("Configuração da sessão")).toBeInTheDocument();
    expect(
      screen.getByText(/Product Owner: cursor \/ composer-2.5/),
    ).toBeInTheDocument();
  });

  it("handles approval already decided from chat", async () => {
    server.use(approvalAlreadyDecidedHandler);
    const user = userEvent.setup();
    renderRunDetail();

    await waitFor(() => {
      expect(screen.getAllByText("Corrigir função add()").length).toBeGreaterThan(0);
    });
    await user.click(
      screen.getByRole("button", { name: labels.runDetail.approveAndContinue }),
    );
    await user.click(screen.getByRole("button", { name: labels.approvals.approve }));

    expect(
      await screen.findByText(labels.approvals.alreadyDecided),
    ).toBeInTheDocument();
  });
});
