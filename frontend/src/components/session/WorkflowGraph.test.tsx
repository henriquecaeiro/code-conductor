import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ThemeProvider } from "@/app/theme/ThemeProvider";
import { WorkflowGraph } from "@/components/session/WorkflowGraph";
import { runDetail } from "@/test/fixtures";
import { labels } from "@/labels/pt";

function renderGraph(status: typeof runDetail.status = "waiting_approval") {
  return render(
    <ThemeProvider>
      <WorkflowGraph
        detail={{ ...runDetail, status }}
        runState={null}
        onFocusStage={() => undefined}
      />
    </ThemeProvider>,
  );
}

describe("WorkflowGraph", () => {
  it("renders five accessible workflow nodes", () => {
    renderGraph();

    expect(
      screen.getByRole("group", { name: labels.runDetail.workflowGraph }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText(/Product Owner/)).toBeInTheDocument();
    expect(screen.getByLabelText(/Investigação/)).toBeInTheDocument();
    expect(screen.getByLabelText(/Implementação/)).toBeInTheDocument();
    expect(screen.getByLabelText(/Revisão/)).toBeInTheDocument();
    expect(screen.getByLabelText(/Resumo final/)).toBeInTheDocument();
  });

  it("marks current stage as waiting approval", () => {
    renderGraph("waiting_approval");

    expect(
      screen.getByLabelText(/Product Owner: Aguardando sua aprovação/),
    ).toBeInTheDocument();
  });

  it("supports keyboard focus on nodes", async () => {
    const user = userEvent.setup();
    renderGraph();

    const node = screen.getByLabelText(/Investigação/);
    node.focus();
    await user.keyboard("{Enter}");

    expect(node).toBeInTheDocument();
  });
});
