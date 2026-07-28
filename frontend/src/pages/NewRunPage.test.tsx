import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { ThemeProvider } from "@/app/theme/ThemeProvider";
import { NewRunPage } from "@/pages/NewRunPage";
import { RUN_ID } from "@/test/fixtures";

function renderNewRun() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <MemoryRouter initialEntries={["/runs/new"]}>
          <Routes>
            <Route path="/runs/new" element={<NewRunPage />} />
            <Route path="/runs/:runId" element={<div>Detalhe {RUN_ID}</div>} />
          </Routes>
        </MemoryRouter>
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("NewRunPage", () => {
  it("validates required fields", async () => {
    const user = userEvent.setup();
    renderNewRun();

    await user.click(screen.getByRole("button", { name: "Criar sessão" }));

    expect(
      await screen.findByText("A solicitação deve ter pelo menos 5 caracteres."),
    ).toBeInTheDocument();
  });

  it("creates run and redirects to details", async () => {
    const user = userEvent.setup();
    renderNewRun();

    await user.type(
      screen.getByLabelText("Solicitação"),
      "Corrigir bug na função add sem alterar testes",
    );
    await user.type(
      screen.getByLabelText("Caminho do repositório"),
      "C:/DEV/sample-repo",
    );
    await user.click(screen.getByRole("button", { name: "Criar sessão" }));

    await waitFor(() => {
      expect(screen.getByText(`Detalhe ${RUN_ID}`)).toBeInTheDocument();
    });
  });

  it("shows five validated stage cards in custom mode", async () => {
    const user = userEvent.setup();
    renderNewRun();

    await user.click(await screen.findByLabelText("Personalizado"));

    expect(screen.getByText("Product Owner")).toBeInTheDocument();
    expect(screen.getByText("Investigação")).toBeInTheDocument();
    expect(screen.getByText("Implementação")).toBeInTheDocument();
    expect(screen.getByText("Revisão")).toBeInTheDocument();
    expect(screen.getByText("Resumo final")).toBeInTheDocument();
    expect(
      screen.getByText(/Revisor precisa usar um provider diferente/i),
    ).toBeInTheDocument();
    expect(
      screen.getByLabelText("Resumo final herda a configuração do Product Owner"),
    ).toBeChecked();
  });
});
