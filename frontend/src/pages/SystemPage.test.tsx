import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { ThemeProvider } from "@/app/theme/ThemeProvider";
import { SystemPage } from "@/pages/SystemPage";

function renderSystem() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <MemoryRouter>
          <SystemPage />
        </MemoryRouter>
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("SystemPage", () => {
  it("shows readiness and local security warning", async () => {
    renderSystem();

    expect(await screen.findByRole("heading", { name: "Sistema" })).toBeInTheDocument();
    expect(
      screen.getByText(/Ambiente local sem autenticação HTTP/i),
    ).toBeInTheDocument();
    expect(screen.getByText("mock")).toBeInTheDocument();
    expect(screen.getByText("Catálogo de runtime")).toBeInTheDocument();
    expect(screen.getByText(/Composer 2.5 — esforços: automatic/)).toBeInTheDocument();
  });
});
