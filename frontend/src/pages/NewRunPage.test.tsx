import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { ThemeProvider } from "@/app/theme/ThemeProvider";
import { NewRunPage } from "@/pages/NewRunPage";
import { RUN_ID, runSummary } from "@/test/fixtures";
import { server } from "@/test/msw/server";

const API_BASE = "http://127.0.0.1";
let lastCreatePayload: Record<string, unknown> | null = null;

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

async function openProviderSelect(
  user: ReturnType<typeof userEvent.setup>,
  stage: string,
) {
  const card = screen.getByTestId(`runtime-stage-${stage}`);
  const providerSelect = within(card).getByLabelText("Provider");
  await user.click(providerSelect);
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

  it("defaults to automatic mode", async () => {
    renderNewRun();
    expect(await screen.findByLabelText("Automático — recomendado")).toBeChecked();
  });

  it("allows changing provider, model and effort in custom mode", async () => {
    lastCreatePayload = null;
    server.use(
      http.post(`${API_BASE}/api/v1/runs`, async ({ request }) => {
        lastCreatePayload = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ ...runSummary, status: "running" }, { status: 201 });
      }),
    );

    const user = userEvent.setup();
    renderNewRun();

    await user.click(await screen.findByLabelText("Personalizado"));

    const poCard = await screen.findByTestId("runtime-stage-product_owner");
    await waitFor(() => {
      expect(within(poCard).getByLabelText("Provider")).not.toBeDisabled();
    });

    await openProviderSelect(user, "product_owner");
    await user.click(await screen.findByRole("option", { name: /^codex/ }));

    await waitFor(() => {
      expect(within(poCard).getByLabelText("Modelo")).not.toBeDisabled();
    });
    await user.click(within(poCard).getByLabelText("Modelo"));
    await user.click(screen.getByRole("option", { name: "GPT-5.5" }));

    await user.click(within(poCard).getByLabelText("Esforço"));
    await user.click(screen.getByRole("option", { name: "Médio" }));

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
      expect(lastCreatePayload).not.toBeNull();
    });

    const execution = lastCreatePayload?.execution_configuration as {
      mode: string;
      stage_profiles: Record<
        string,
        { provider: string; model: string; reasoning_effort: string }
      >;
    };

    expect(execution.mode).toBe("custom");
    expect(execution.stage_profiles.product_owner).toEqual({
      provider: "codex",
      model: "gpt-5.5",
      reasoning_effort: "medium",
    });
  });

  it("blocks reviewer provider equal to implementer", async () => {
    const user = userEvent.setup();
    renderNewRun();

    await user.click(await screen.findByLabelText("Personalizado"));

    await openProviderSelect(user, "implementation");
    await user.click(await screen.findByRole("option", { name: /^codex/ }));

    const reviewCard = screen.getByTestId("runtime-stage-review");
    await openProviderSelect(user, "review");

    expect(
      screen.getByRole("option", { name: /codex — usado pelo Implementador/ }),
    ).toHaveAttribute("aria-disabled", "true");
    expect(within(reviewCard).getByLabelText("Provider")).not.toHaveValue("codex");
  });

  it("inherits final summary from product owner by default", async () => {
    const user = userEvent.setup();
    renderNewRun();

    await user.click(await screen.findByLabelText("Personalizado"));

    expect(
      screen.getByLabelText("Usar a mesma configuração do Product Owner"),
    ).toBeChecked();

    const finalCard = screen.getByTestId("runtime-stage-final_summary");
    expect(
      within(finalCard).getByRole("combobox", { name: "Provider" }),
    ).toHaveAttribute("aria-disabled", "true");

    await user.click(
      screen.getByLabelText("Usar a mesma configuração do Product Owner"),
    );
    await waitFor(() => {
      expect(
        within(finalCard).getByRole("combobox", { name: "Provider" }),
      ).not.toHaveAttribute("aria-disabled", "true");
    });
  });
});
