import { render, screen } from "@testing-library/react";
import { ThemeProvider } from "@/app/theme/ThemeProvider";
import { WorkflowStepper } from "@/components/common/WorkflowStepper";
import { UsageSummary } from "@/components/common/UsageSummary";
import { EventTimeline } from "@/components/common/EventTimeline";
import { usageReport, events } from "@/test/fixtures";

describe("domain components", () => {
  it("renders workflow stepper", () => {
    render(
      <ThemeProvider>
        <WorkflowStepper currentStage="product_owner" status="waiting_approval" />
      </ThemeProvider>,
    );

    expect(screen.getByLabelText("Pipeline da execução")).toBeInTheDocument();
    expect(screen.getByText("Product Owner")).toBeInTheDocument();
  });

  it("renders usage summary with unknown cost", () => {
    render(
      <ThemeProvider>
        <UsageSummary usage={usageReport} />
      </ThemeProvider>,
    );

    expect(screen.getByText(/Não informado pelo provider/i)).toBeInTheDocument();
  });

  it("renders event timeline", () => {
    render(
      <ThemeProvider>
        <EventTimeline events={events} />
      </ThemeProvider>,
    );

    expect(screen.getByText(/Execução criada/i)).toBeInTheDocument();
  });
});
