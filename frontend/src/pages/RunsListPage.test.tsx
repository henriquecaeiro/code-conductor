import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { ThemeProvider } from "@/app/theme/ThemeProvider";
import { RunsListPage } from "@/pages/RunsListPage";
import { labels } from "@/labels/pt";

function renderRunsList(initial = "/runs") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

  return render(
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <MemoryRouter initialEntries={[initial]}>
          <Routes>
            <Route path="/runs" element={<RunsListPage />} />
          </Routes>
        </MemoryRouter>
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

describe("RunsListPage", () => {
  it("lists runs and supports status filter in URL", async () => {
    renderRunsList("/runs?status=waiting_approval");

    expect(
      await screen.findByRole("heading", { name: labels.runs.title }),
    ).toBeInTheDocument();
    expect(await screen.findByText(/3e115fb3/i)).toBeInTheDocument();
  });

  it("updates search param when filtering status", async () => {
    const user = userEvent.setup();
    renderRunsList();

    await screen.findByText(/3e115fb3/i);

    const select = screen.getByRole("combobox", {
      name: labels.runs.filterStatus,
    });
    await user.click(select);
    await user.click(await screen.findByRole("option", { name: "Em andamento" }));

    expect(select).toHaveTextContent("Em andamento");
  });
});
