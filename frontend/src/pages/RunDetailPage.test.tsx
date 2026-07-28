import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { ThemeProvider } from "@/app/theme/ThemeProvider";
import { RunDetailPage } from "@/pages/RunDetailPage";
import { RUN_ID } from "@/test/fixtures";
import { server } from "@/test/msw/server";
import { approvalAlreadyDecidedHandler } from "@/test/msw/handlers";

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
  it("shows pipeline and specification tab", async () => {
    renderRunDetail();

    expect(
      await screen.findByRole("heading", { name: "Corrigir função add()" }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Pipeline da execução")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("tab", { name: "Especificação" }));

    expect(
      await screen.findByText("Garantir que add() soma dois números corretamente."),
    ).toBeInTheDocument();
  });

  it("handles approval already decided", async () => {
    server.use(approvalAlreadyDecidedHandler);
    const user = userEvent.setup();
    renderRunDetail();

    await screen.findByRole("heading", { name: "Corrigir função add()" });
    await user.click(screen.getByRole("button", { name: "Aprovar" }));
    await user.click(screen.getByRole("button", { name: "Aprovar" }));

    expect(
      await screen.findByText("Esta aprovação já foi decidida."),
    ).toBeInTheDocument();
  });
});
