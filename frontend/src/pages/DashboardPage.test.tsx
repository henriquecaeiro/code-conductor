import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { ThemeProvider } from "@/app/theme/ThemeProvider";
import { DashboardPage } from "@/pages/DashboardPage";

function renderWithProviders(ui: React.ReactElement, route = "/") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("DashboardPage", () => {
  it("renders dashboard metrics from API", async () => {
    renderWithProviders(<DashboardPage />);

    expect(await screen.findByRole("heading", { name: "Painel" })).toBeInTheDocument();
    expect(await screen.findByText("Total de execuções")).toBeInTheDocument();
    expect(screen.getAllByText("1").length).toBeGreaterThan(0);
  });
});
