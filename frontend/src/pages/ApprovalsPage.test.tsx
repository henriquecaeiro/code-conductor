import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { ThemeProvider } from "@/app/theme/ThemeProvider";
import { ApprovalsPage } from "@/pages/ApprovalsPage";

function renderApprovals() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <MemoryRouter>
          <ApprovalsPage />
        </MemoryRouter>
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("ApprovalsPage", () => {
  it("lists pending approvals", async () => {
    renderApprovals();

    expect(
      await screen.findByRole("heading", { name: "Central de aprovações" }),
    ).toBeInTheDocument();
    expect(
      await screen.findByText(/Aprovar especificação antes da investigação/i),
    ).toBeInTheDocument();
  });
});
